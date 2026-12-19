"""The live radio channels of Yle and helpers for their schedules."""

from __future__ import annotations

import unicodedata
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from .constants import ICECAST_URL_TEMPLATE, SCHEDULE_TIMEZONE
from .helpers import label_value, labels_by_type

GROUP_RADIO_SUOMI = "radio-suomi"
GROUP_VEGA = "vega"
GROUP_NAMES: dict[str, str] = {
    GROUP_RADIO_SUOMI: "Yle Radio Suomi",
    GROUP_VEGA: "Yle Vega",
}


@dataclass(frozen=True, slots=True)
class YleChannel:
    """A live radio channel: its Areena id, its name and its Icecast mount."""

    channel_id: str
    name: str
    mount: str
    group: str | None = None


@dataclass(slots=True)
class YleProgramme:
    """A programme of a channel's schedule."""

    title: str
    description: str | None
    start: datetime
    end: datetime
    region: str | None


def _suomi(city_id: str, city: str, mount: str) -> YleChannel:
    """Build a regional Yle Radio Suomi channel."""
    return YleChannel(
        f"yle-radio-suomi-{city_id}", f"Yle Radio Suomi {city}", mount, GROUP_RADIO_SUOMI
    )


def _vega(region_id: str, region: str, mount: str) -> YleChannel:
    """Build a regional Yle Vega channel."""
    return YleChannel(f"radio-vega-{region_id}", f"Yle Vega {region}", mount, GROUP_VEGA)


# The Areena channel ids come from the Areena radio guide. Icecast has no listing of its
# mounts and does not name them after the channel ids, so the two are paired here. Yle
# Mondo has no Icecast mount and is left out.
CHANNELS: tuple[YleChannel, ...] = (
    YleChannel("yle-radio-1", "Yle Radio 1", "YleRadio1"),
    YleChannel("ylex", "YleX", "YleX"),
    YleChannel("yle-klassinen", "Yle Klassinen", "YleKlassinen"),
    YleChannel("yle-x3m", "Yle X3M", "YleX3M"),
    YleChannel("yle-sami-radio", "Yle Sámi Radio", "YleSami"),
    _suomi("helsinki", "Helsinki", "YleRS"),
    _suomi("hameenlinna", "Hämeenlinna", "YleHameenlinna"),
    _suomi("joensuu", "Joensuu", "YleJoensuu"),
    _suomi("jyvaskyla", "Jyväskylä", "YleJKL"),
    _suomi("kajaani", "Kajaani", "YleKajaani"),
    _suomi("kokkola", "Kokkola", "YleKokkola"),
    _suomi("kotka", "Kotka", "YleKotka"),
    _suomi("kuopio", "Kuopio", "YleKuopio"),
    _suomi("lahti", "Lahti", "YleLahti"),
    _suomi("lappeenranta", "Lappeenranta", "YleLPR"),
    _suomi("mikkeli", "Mikkeli", "YleMikkeli"),
    _suomi("oulu", "Oulu", "YleOulu"),
    _suomi("pori", "Pori", "YlePori"),
    _suomi("rovaniemi", "Rovaniemi", "YleRovaniemi"),
    _suomi("seinajoki", "Seinäjoki", "YleSeinajoki"),
    _suomi("tampere", "Tampere", "YleTampere"),
    _suomi("turku", "Turku", "YleTurku"),
    _suomi("vaasa", "Vaasa", "YleVaasa"),
    _vega("huvudstadsregionen", "Huvudstadsregionen", "YleVega"),
    _vega("vastnyland", "Västnyland", "YleVegaVastnyland"),
    _vega("aboland", "Åboland", "YleVegaAboland"),
    _vega("osterbotten", "Österbotten", "YleVegaOsterbotten"),
    _vega("ostnyland", "Östnyland", "YleVegaOstnyland"),
)
_CHANNELS_BY_ID: dict[str, YleChannel] = {channel.channel_id: channel for channel in CHANNELS}


def get_channel(channel_id: str) -> YleChannel | None:
    """
    Return the live radio channel with the given Areena id.

    :param channel_id: The Areena channel id, e.g. ``yle-radio-1``.
    """
    return _CHANNELS_BY_ID.get(channel_id)


def channels_in_group(group: str | None) -> list[YleChannel]:
    """
    Return the channels of a regional group, or the national channels for None.

    :param group: The group id, e.g. ``radio-suomi``, or None.
    """
    return [channel for channel in CHANNELS if channel.group == group]


def search_channels(query: str) -> list[YleChannel]:
    """
    Return the channels whose name holds every word of the query.

    Letters with accents also match their plain form, so ``abo`` finds Åboland.

    :param query: The search query.
    """
    words = _normalize(query).split()
    if not words:
        return []
    return [
        channel for channel in CHANNELS if all(word in _normalize(channel.name) for word in words)
    ]


def channel_stream_url(channel: YleChannel) -> str:
    """
    Return the Icecast stream url of a channel.

    :param channel: The live radio channel.
    """
    return ICECAST_URL_TEMPLATE.format(mount=channel.mount)


def schedule_date(now: datetime) -> str:
    """
    Return the schedule day of a moment, which follows Finnish time.

    :param now: The moment, with a timezone.
    """
    return now.astimezone(ZoneInfo(SCHEDULE_TIMEZONE)).date().isoformat()


def parse_current_programme(payload: dict[str, Any], now: datetime) -> YleProgramme | None:
    """
    Return the programme on air at the given moment from a schedule response.

    The programme times are used rather than the broadcast status of the response, so a
    cached schedule stays correct.

    :param payload: The parsed response of the schedule endpoint.
    :param now: The moment, with a timezone.
    """
    data = payload.get("data")
    if not isinstance(data, list):
        return None
    for card in data:
        if not isinstance(card, dict):
            continue
        programme = _programme_from_card(card)
        if programme is not None and programme.start <= now < programme.end:
            return programme
    return None


def _programme_from_card(card: dict[str, Any]) -> YleProgramme | None:
    """Build a programme from a schedule card, or None if it lacks its title or times."""
    title = card.get("title")
    if not isinstance(title, str) or not title.strip():
        return None
    labels = labels_by_type(card)
    start = _parse_datetime(label_value(labels.get("broadcastStartDate")))
    end = _parse_datetime(label_value(labels.get("broadcastEndDate")))
    if start is None or end is None:
        return None
    description = card.get("description")
    return YleProgramme(
        title=title.strip(),
        description=description.strip()
        if isinstance(description, str) and description.strip()
        else None,
        start=start,
        end=end,
        region=label_value(labels.get("region")),
    )


def _parse_datetime(value: str | None) -> datetime | None:
    """Parse an ISO 8601 timestamp that carries its timezone."""
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    return parsed if parsed.tzinfo is not None else None


def _normalize(text: str) -> str:
    """Fold the case of a text and strip its accents."""
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    return "".join(char for char in decomposed if not unicodedata.combining(char))

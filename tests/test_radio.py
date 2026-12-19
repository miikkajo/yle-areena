"""Tests of the live radio channels, their schedules and playback."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any, cast
from unittest.mock import AsyncMock

import pytest
from music_assistant_models.enums import ContentType, MediaType, StreamType
from music_assistant_models.errors import (
    MediaNotFoundError,
    ProviderUnavailableError,
    ResourceTemporarilyUnavailable,
)
from music_assistant_models.media_items import Radio

import yle_areena as yle_areena_module
from yle_areena.constants import DOMAIN
from yle_areena.radio import (
    CHANNELS,
    GROUP_NAMES,
    channel_stream_url,
    channels_in_group,
    get_channel,
    parse_current_programme,
    schedule_date,
    search_channels,
)

if TYPE_CHECKING:
    from music_assistant_models.media_items import BrowseFolder

    from yle_areena import YleAreenaProvider

NOW = datetime(2026, 12, 19, 10, 30, tzinfo=UTC)


def _schedule_card(
    title: str, start: str, end: str, region: str = "World", description: str = ""
) -> dict[str, Any]:
    """Build a programme card as the schedule endpoint returns one."""
    return {
        "title": title,
        "description": description,
        "pointer": {"type": "program", "uri": "yleareena://items/1-78774804"},
        "labels": [
            {"type": "broadcastStartDate", "raw": start, "rawType": "date"},
            {"type": "broadcastEndDate", "raw": end, "rawType": "date"},
            {"type": "region", "raw": region},
        ],
    }


def _schedule(region: str = "World") -> dict[str, Any]:
    """Build a schedule with the programme on air at NOW in the middle."""
    return {
        "data": [
            _schedule_card("Aamu", "2026-12-19T06:00:00+02:00", "2026-12-19T12:00:00+02:00"),
            _schedule_card(
                "Päivä",
                "2026-12-19T12:00:00+02:00",
                "2026-12-19T13:00:00+02:00",
                region=region,
                description="Kuvaus",
            ),
            _schedule_card("Ilta", "2026-12-19T13:00:00+02:00", "2026-12-19T18:00:00+02:00"),
        ]
    }


def test_channel_ids_and_mounts_are_unique() -> None:
    """Every channel has its own Areena id and Icecast mount."""
    assert len({channel.channel_id for channel in CHANNELS}) == len(CHANNELS)
    assert len({channel.mount for channel in CHANNELS}) == len(CHANNELS)
    assert all(channel.group in (None, *GROUP_NAMES) for channel in CHANNELS)


def test_get_channel_and_stream_url() -> None:
    """A channel is found by its Areena id and streams from its Icecast mount."""
    channel = get_channel("yle-radio-suomi-lappeenranta")
    assert channel is not None
    assert channel_stream_url(channel) == "https://icecast.live.yle.fi/radio/YleLPR/icecast.audio"
    assert get_channel("yle-mondo") is None


def test_channels_in_group() -> None:
    """The national channels have no group, the regional ones are grouped."""
    national = [channel.channel_id for channel in channels_in_group(None)]
    assert "yle-radio-1" in national
    assert "yle-radio-suomi-oulu" not in national
    assert all(channel.group == "vega" for channel in channels_in_group("vega"))
    assert len(channels_in_group("radio-suomi")) == 18


def test_search_channels() -> None:
    """Search matches every word of the query, ignoring case and accents."""
    assert [channel.channel_id for channel in search_channels("ylex")] == ["ylex"]
    assert [channel.channel_id for channel in search_channels("abo")] == ["radio-vega-aboland"]
    assert [channel.channel_id for channel in search_channels("suomi seinajoki")] == [
        "yle-radio-suomi-seinajoki"
    ]
    assert search_channels("  ") == []


def test_schedule_date_follows_finnish_time() -> None:
    """Just before midnight UTC it is already the next day in Finland."""
    assert schedule_date(datetime(2026, 12, 19, 22, 30, tzinfo=UTC)) == "2026-12-20"
    assert schedule_date(NOW) == "2026-12-19"


def test_parse_current_programme() -> None:
    """The programme on air is picked by its times, not by the cached status."""
    programme = parse_current_programme(_schedule(region="Finland"), NOW)
    assert programme is not None
    assert programme.title == "Päivä"
    assert programme.description == "Kuvaus"
    assert programme.region == "Finland"
    later = datetime(2026, 12, 19, 11, 30, tzinfo=UTC)
    current = parse_current_programme(_schedule(), later)
    assert current is not None
    assert current.title == "Ilta"


def test_parse_current_programme_without_match() -> None:
    """A schedule without a programme on air, or a broken one, gives None."""
    assert parse_current_programme({"data": []}, NOW) is None
    assert parse_current_programme({}, NOW) is None
    broken = {"data": [{"title": "Ohjelma", "labels": [{"type": "broadcastStartDate"}]}]}
    assert parse_current_programme(broken, NOW) is None


async def test_browse_radio_root(provider: YleAreenaProvider) -> None:
    """The radio folder lists the national channels followed by the regional groups."""
    items = await provider.browse(f"{DOMAIN}://radio")
    radios = [item for item in items if isinstance(item, Radio)]
    folders = cast("list[BrowseFolder]", [item for item in items if not isinstance(item, Radio)])
    assert radios[0].item_id == "yle-radio-1"
    assert radios[0].metadata.images
    assert [folder.path for folder in folders] == [
        f"{DOMAIN}://radio/radio-suomi",
        f"{DOMAIN}://radio/vega",
    ]


async def test_browse_radio_group(provider: YleAreenaProvider) -> None:
    """A regional group lists its channels."""
    items = await provider.browse(f"{DOMAIN}://radio/vega")
    assert all(isinstance(item, Radio) for item in items)
    assert len(items) == 5


async def test_search_returns_radios(provider: YleAreenaProvider) -> None:
    """Radio search needs no request to Yle."""
    search = AsyncMock()
    provider._search_podcasts = search  # type: ignore[method-assign]
    result = await provider.search("klassinen", [MediaType.RADIO], 5)
    assert [radio.item_id for radio in result.radio] == ["yle-klassinen"]
    search.assert_not_awaited()


async def test_get_radio(provider: YleAreenaProvider) -> None:
    """A radio is returned for a known channel id and refused for an unknown one."""
    radio = await provider.get_radio("ylex")
    assert radio.name == "YleX"
    with pytest.raises(MediaNotFoundError):
        await provider.get_radio("yle-mondo")


async def test_get_library_radios_skips_unknown_channels(
    provider: YleAreenaProvider, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Library radios are refreshed from the channel table; a dropped channel is skipped."""
    library = [await provider.get_radio("ylex"), await provider.get_radio("yle-radio-1")]
    next(iter(library[1].provider_mappings)).item_id = "yle-gone"

    async def _library_items(*_args: Any, **_kwargs: Any) -> Any:
        for radio in library:
            yield radio

    monkeypatch.setattr(provider.mass.music.radio, "iter_library_items_by_prov_id", _library_items)
    synced = [radio async for radio in provider.get_library_radios()]
    assert [radio.item_id for radio in synced] == ["ylex"]


async def test_radio_stream_details_show_programme(
    provider: YleAreenaProvider, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A live channel streams from Icecast and shows the programme on air."""
    monkeypatch.setattr(provider, "_get_schedule", AsyncMock(return_value=_schedule()))
    monkeypatch.setattr(yle_areena_module, "utc", lambda: NOW)
    details = await provider.get_stream_details("yle-radio-1", MediaType.RADIO)
    assert details.path == "https://icecast.live.yle.fi/radio/YleRadio1/icecast.audio"
    assert details.stream_type == StreamType.HTTP
    assert details.audio_format.content_type == ContentType.AAC
    assert not details.can_seek
    assert details.stream_metadata is not None
    assert details.stream_metadata.title == "Päivä"
    assert details.stream_metadata.artist == "Yle Radio 1"
    assert details.stream_metadata_update_callback is not None


async def test_now_playing_follows_the_schedule(
    provider: YleAreenaProvider, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The now playing update moves to the next programme once it is on air."""
    monkeypatch.setattr(provider, "_get_schedule", AsyncMock(return_value=_schedule()))
    monkeypatch.setattr(yle_areena_module, "utc", lambda: NOW)
    details = await provider.get_stream_details("ylex", MediaType.RADIO)
    monkeypatch.setattr(
        yle_areena_module, "utc", lambda: datetime(2026, 12, 19, 11, 30, tzinfo=UTC)
    )
    assert details.stream_metadata_update_callback is not None
    await details.stream_metadata_update_callback(details, 3600)
    assert details.stream_metadata is not None
    assert details.stream_metadata.title == "Ilta"


async def test_radio_plays_without_schedule(
    provider: YleAreenaProvider, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A schedule that cannot be read leaves the channel name as now playing."""
    monkeypatch.setattr(
        provider, "_get_schedule", AsyncMock(side_effect=ResourceTemporarilyUnavailable("down"))
    )
    details = await provider.get_stream_details("yle-x3m", MediaType.RADIO)
    assert details.stream_metadata is not None
    assert details.stream_metadata.title == "Yle X3M"


async def test_radio_refuses_finland_only_programme_abroad(
    provider: YleAreenaProvider, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A programme on air that Yle limits to Finland is not streamed from another country."""
    monkeypatch.setattr(
        provider, "_get_schedule", AsyncMock(return_value=_schedule(region="Finland"))
    )
    monkeypatch.setattr(yle_areena_module, "utc", lambda: NOW)
    monkeypatch.setattr(provider, "_get_country_code", AsyncMock(return_value="SE"))
    with pytest.raises(ProviderUnavailableError):
        await provider.get_stream_details("yle-radio-1", MediaType.RADIO)


async def test_radio_world_programme_needs_no_location(
    provider: YleAreenaProvider, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A programme that Yle offers worldwide needs no location lookup."""
    monkeypatch.setattr(provider, "_get_schedule", AsyncMock(return_value=_schedule()))
    monkeypatch.setattr(yle_areena_module, "utc", lambda: NOW)
    country = AsyncMock(return_value="SE")
    monkeypatch.setattr(provider, "_get_country_code", country)
    await provider.get_stream_details("yle-radio-1", MediaType.RADIO)
    country.assert_not_awaited()

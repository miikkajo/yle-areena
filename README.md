# Yle Areena for Music Assistant

A community provider for [Music Assistant](https://music-assistant.io) that plays live radio and
podcasts from [Yle Areena](https://areena.yle.fi/podcastit), the service of the Finnish public
broadcaster.

## What it does

- Listen to the live Yle radio channels, including the regional Yle Radio Suomi and Yle Vega
  channels, with the programme on air as now playing information. Yle Mondo has no public
  stream and is not offered.
- Search the Areena podcast catalogue and browse its podcast categories.
- Add podcasts to the Music Assistant library and follow their new episodes.
- Play episodes, also the ones that Yle publishes without a podcast feed enclosure (such as music
  programmes): their stream is resolved from the Areena player when playback starts.
- Choose between the Finnish and the Swedish catalogue in the provider settings.

No account is needed. Episodes and live programmes that Yle only offers in Finland are only played
when the server is in Finland, and content-protected programmes are not played at all.

## Install

Enable the community catalog in the Marketplace of your Music Assistant server (an administrator
does this), then install **Yle Areena** from it and add it under Settings > Music sources.

## Support

This provider is maintained in this repository, not by the Music Assistant project. Report problems
in the [issues](https://github.com/miikkajo/yle-areena/issues).

## Development

With [uv](https://docs.astral.sh/uv/) and ffmpeg 8 or newer:

```sh
uv sync
uv run pre-commit install
uv run pytest
scripts/run.sh  # a server with this provider on http://localhost:8095
```

The development container in `.devcontainer` sets all of this up. `AGENTS.md` lists the rules the
code follows; the server version it is developed against is the `music-assistant` line in
`pyproject.toml`.

## Releasing

Publish a GitHub release (not a pre-release) whose tag is the version, such as `v1.0.0`. The
community catalog picks it up after its checks pass.

## Licence

Apache-2.0.

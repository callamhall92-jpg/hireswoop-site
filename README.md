# hireswoop.co.uk

Static site for Hireswoop. `build.py` reads the tool catalogue, the guides and the live directory data and writes the pages to `dist/`;
the `build` workflow runs the tests and the build daily and on every push to `main`, publishes to GitHub Pages, then tells Bing what changed.

- `catalogue.json`: every category and tool, with descriptions and pre-hire checks.
- `config.json`: site address, form and tracking endpoints, and the `launched` and `booking_open` switches.
- `guides.json` and `templates/guides/`: published guides. `docs/guide-writer.md` is the brief for writing a new one, and `guide_queue.json` is the list of topics.
- `python build.py tests/sample_data.json` builds from sample data; `python -m pytest -q` runs the checks.

Created by Callam Hall.

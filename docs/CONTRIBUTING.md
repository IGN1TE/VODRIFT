# Contributing

Thanks for helping build VODRIFT.

## Development expectations
- Keep UI, integration, AI, media, and publishing logic separated.
- Prefer small, testable modules with type hints.
- Keep optional heavy AI dependencies out of the base install until needed.
- Add tests for new processing logic and platform adapters.
- Never commit credentials, tokens, cookies, private recordings, or generated media.
- Document platform API permissions and review requirements before implementing publishing.

## Workflow
1. Create a focused branch from main.
2. Make a small change with a clear commit message.
3. Run the test suite and relevant manual checks.
4. Open a pull request describing behavior, test evidence, and known limitations.

## Code style
Use standard Python conventions, type hints, and clear names. Avoid long-running media or network work on the UI thread; use background workers and report progress safely.

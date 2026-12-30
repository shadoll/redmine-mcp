# 06. Testing

## Unit tests

`tests/test_tools.py` has unit tests with a mocked HTTP layer for the comment tools, the checked writes and the security controls. Not all other tools have tests.

```bash
docker build -f container/Containerfile -t redmine-mcp .
docker run --rm -v "$PWD/tests:/app/tests:ro" redmine-mcp python -m unittest tests.test_tools
```

CI runs these tests before each release.

## Test against a throwaway Redmine

1. Start the official image `redmine:<version of your instance>` on a private container network.
2. Make test users and roles with `bin/rails runner`. Enable the REST API.
3. Set `REDMINE_URL` to this instance and `REDMINE_ALLOW_HTTP=true`. Call the tools.
4. Remove the container and the network.

Do not test write tools against a production Redmine.

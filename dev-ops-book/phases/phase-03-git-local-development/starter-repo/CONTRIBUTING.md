# Contributing

1. Branch from the latest `main` using `feat/<short-topic>` or `fix/<short-topic>`.
2. Keep changes focused and use conventional commit subjects such as
   `feat(booking): make requests idempotent`.
3. Run the tests and `git diff --check`; include relevant results in the pull request.
4. Request review and pass required checks before merging.
5. Never commit credentials, `.env` files, private keys, cloud state, or customer data.

Use the canonical service names and port contract from the TicketFlow architecture
catalog. Contract changes must update the catalog and dependent deployment examples
in the same reviewed change.

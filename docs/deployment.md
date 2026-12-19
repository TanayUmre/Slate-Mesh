# Deployment checklist

Local Compose is the verified distributed demonstration. The cloud files are templates for a single API service and separately hosted static client. No provisioned service or free plan availability is assumed.

1. Prepare a private PostgreSQL database and a Redis service that supports native Pub/Sub. Use a direct database connection and TLS. Supply DATABASE_URL in SQLAlchemy asyncpg form, for example postgresql+asyncpg://USER:PERCENT_ENCODED_PASSWORD@HOST/DB?ssl=verify-full. Supply REDIS_URL in rediss:// form. Keep all credentials in host environment settings. Do not paste them into Git, screenshots or client variables.
2. Use backend/Dockerfile for the web service. render.yaml describes a single Docker instance listening on 8000. Choose a host that routes WebSocket upgrades to that port. Set JWT_SECRET to a strong random secret shared by the migration runner and every API instance. ORIGINS must contain the exact HTTPS client origin without a trailing slash. Separate additional origins with commas and no spaces.
3. Before routing traffic, run Alembic once per release against the target database. For an already built local image and environment variables securely loaded into the shell, run the following command.

```sh
docker run --rm -e DATABASE_URL -e REDIS_URL -e ORIGINS -e JWT_SECRET slatemesh-api alembic upgrade head
```

4. Configure Vercel with frontend as the project root. Set VITE_API_URL to the HTTPS API origin without a trailing slash. Only this public URL belongs in the client environment. The client derives wss from https. Rebuild after any URL change. Confirm the deployed client URL matches ORIGINS.
5. Verify /health/ready, registration, a live two-profile session, reconnect and revocation over HTTPS/WSS. Keep the database and Redis private. Add perimeter limits, backups, observability and a secret-rotation plan before inviting public traffic. Review quotas and avoid enabling paid resources without approval.

The GitHub workflow runs tests and builds on pushes and pull requests. It has no deployment step. Production credentials are unnecessary for CI. For local frontend development use npm run dev in frontend with Compose running. The Vite proxy forwards /api and /ws to localhost:8080. The default origin list includes localhost:5173.

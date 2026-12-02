# Stage 1: Build React frontend
FROM node:20-slim AS builder

WORKDIR /app/frontend

COPY frontend/package.json frontend/yarn.lock* ./
RUN yarn install --frozen-lockfile || yarn install

COPY frontend/ ./

# Create React App inlines REACT_APP_* variables at BUILD time, so anything
# the browser needs must be present here — not just in the runtime container.
# Pass the Clerk key with either:
#   docker build --build-arg REACT_APP_CLERK_PUBLISHABLE_KEY=pk_live_...
# or, on Render, by declaring it as an Environment Variable (Render forwards
# service env vars to the build as --build-arg automatically).
#
# If it's absent the app still builds and runs, just with sign-in disabled
# (see frontend/src/lib/clerk.js) rather than rendering a blank page.
ARG REACT_APP_CLERK_PUBLISHABLE_KEY=""

# Build with empty BACKEND_URL so API calls use same-origin
RUN REACT_APP_BACKEND_URL="" \
    REACT_APP_CLERK_PUBLISHABLE_KEY="$REACT_APP_CLERK_PUBLISHABLE_KEY" \
    yarn build && \
    if [ -n "$REACT_APP_CLERK_PUBLISHABLE_KEY" ]; then \
      echo "Clerk key baked into frontend build."; \
    else \
      echo "WARNING: REACT_APP_CLERK_PUBLISHABLE_KEY not set — auth disabled in this build."; \
    fi


# Stage 2: Python runtime with backend + built frontend
FROM python:3.11-slim AS runtime

# Install ffmpeg
RUN apt-get update && \
    apt-get install -y --no-install-recommends ffmpeg && \
    rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Install Python dependencies
COPY backend/requirements.txt /app/backend/requirements.txt
RUN pip install --no-cache-dir -r /app/backend/requirements.txt

# Install yt-dlp via pip (ensures latest version)
RUN pip install --no-cache-dir yt-dlp

# Copy backend source
COPY backend/ /app/backend/

# The RVM matting model (15MB binary) is never committed to git; fetch the
# pinned official release at image build and verify its checksum, so the
# deployed image carries it beside the backend exactly as a vendored file
# would. A failed download or checksum fails the build, never the runtime.
RUN python -c "\
import hashlib, urllib.request; \
url='https://github.com/PeterL1n/RobustVideoMatting/releases/download/v1.0.0/rvm_mobilenetv3_fp32.onnx'; \
dest='/app/backend/models/rvm_mobilenetv3_fp32.onnx'; \
urllib.request.urlretrieve(url, dest); \
digest=hashlib.sha256(open(dest,'rb').read()).hexdigest(); \
assert digest=='88d4531297118f595bf2fd60f6f566aec2e559393802d1f436c380f0cbbd2828', digest; \
print('RVM matting model fetched and verified:', digest)"

# Ensure storage directories exist (videos/frames/uploads/generated/templates/db)
RUN mkdir -p /app/backend/storage/videos /app/backend/storage/frames \
             /app/backend/storage/uploads /app/backend/storage/generated \
             /app/backend/storage/templates

# IMPORTANT: this layer exists to invalidate the COPY --from=builder below.
# Without it BuildKit reuses the previous runtime layer and serves a STALE
# frontend while the backend is new, which looks like "my deploy didn't
# happen" and, worse, like random client-side crashes.
#
# The version is derived from the built asset manifest rather than hand-written
# as a date. A hand-edited string silently went stale once already, so any
# frontend change that altered a hashed asset filename now changes this value
# automatically and the COPY is forced to re-run.
RUN set -eu; \
    digest=$(md5sum /app/frontend/build/asset-manifest.json | cut -d' ' -f1); \
    echo "FRONTEND_VERSION=auto-${digest}" > /tmp/frontend_version.txt
COPY --from=builder /app/frontend/build /app/frontend_build/

# Expose the application port
EXPOSE 8080

# Run from backend directory so uvicorn can find server:app
WORKDIR /app/backend

CMD ["sh", "-c", "uvicorn server:app --host 0.0.0.0 --port ${PORT:-8080}"]

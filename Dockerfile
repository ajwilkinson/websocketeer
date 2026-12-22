FROM python:3.13-slim

WORKDIR /app

COPY pyproject.toml README.md LICENSE ./
COPY src ./src
RUN pip install --no-cache-dir .

RUN useradd --system websocketeer
USER websocketeer

# Inside a container the server must accept connections from outside it.
ENV WEBSOCKETEER_HOST=0.0.0.0
EXPOSE 8765

CMD ["websocketeer"]

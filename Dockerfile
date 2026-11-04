FROM golang:1.27-alpine AS build

WORKDIR /src
COPY go.mod go.sum ./
RUN go mod download
COPY . .
RUN go build -o /out/upishield-api ./cmd/api

FROM alpine:3.22
COPY --from=build /out/upishield-api /usr/local/bin/upishield-api
EXPOSE 8080
ENTRYPOINT ["/usr/local/bin/upishield-api"]

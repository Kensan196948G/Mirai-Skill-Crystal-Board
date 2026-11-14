# ADR-0001 置き場所: native systemd とローカル PostgreSQL

- 状態: 採択（PoC。O-11 の回答で見直す）
- 日付: 2026-11-14

## 背景
詳細設計書 4章・11章は、配置を Docker Compose（社内サーバー）としている（仮、A-05）。
いっぽう、このサーバーの運用方針は「Docker を使わない」（2026-09-04）で、新規の DB にはローカル PostgreSQL を使う。

## 決定
- api はsystemd ユーザーユニット `mscb-api` で動かし、127.0.0.1:8770 で待ち受ける。worker は `mscb-worker.timer` から1分ごとに起動する。
- DB はローカル PostgreSQL（開発は PG16）で、`mscb_dev`・`mscb_test`・`mscb_preview` を使う。
- 外からの経路は、cloudflared のトンネルだけにする（P-01）。PostgreSQL のポートは公開しない。
- 詳細設計書 2章の「api より内側は変わらない」に従い、変えるのは配置の定義だけにする。

## 影響
- compose の `read_only` やネットワークの分離（edge / core / ai）は、ユーザーユニットの `NoNewPrivileges` と 127.0.0.1 待ち受けで代わりにする。ai-port の外向き通信を絞る設定は、生成AIが決まってから設計する。
- CI でも、コンテナを使わず runner に同梱の PostgreSQL を使う。

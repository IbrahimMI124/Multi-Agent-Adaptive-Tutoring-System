# agentic-learning-platform/infra/librechat/bridge_proxy.py

Forwards LibreChat completion requests over the local Unix socket and reports a service-unavailable error when that connection fails.

It defines: `function forward`.

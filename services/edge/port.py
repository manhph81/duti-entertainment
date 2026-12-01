"""EdgePort adapter, in-process (ADR-0018 §2): each method calls the function it is named after.

Generated: python tools/arch/gen_port.py edge Edge services.edge.public_url:get:public_url_get services.edge.public_url:allowed:public_url_allowed services.edge.public_url:listen:public_url_listen services.edge.public_url:on_public_port:public_url_on_public_port services.edge.public_url:port:public_url_port services.edge.public_url:save:public_url_save services.edge.public_url:source:public_url_source services.edge.public_url:ui_port:public_url_ui_port services.edge.public_url:webhook_url:public_url_webhook_url
Module attributes are looked up at call time, so a test that patches the function still applies."""

from __future__ import annotations

from services.edge import public_url as _public_url


class EdgeAdapter:
    def public_url_get(self):
        return _public_url.get()

    def public_url_allowed(self, method, path):
        return _public_url.allowed(method, path)

    def public_url_listen(self):
        return _public_url.listen()

    def public_url_on_public_port(self, scope):
        return _public_url.on_public_port(scope)

    def public_url_port(self):
        return _public_url.port()

    def public_url_save(self, value):
        return _public_url.save(value)

    def public_url_source(self):
        return _public_url.source()

    def public_url_ui_port(self):
        return _public_url.ui_port()

    def public_url_webhook_url(self, base=None):
        return _public_url.webhook_url(base)

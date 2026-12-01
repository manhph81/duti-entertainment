"""Duti Entertainment services (ADR-0007, ADR-0016). Importing any service loads the machine settings of .env like studio/__init__ did in AI-film-studio."""

import libs.platform  # noqa: E402,F401  (load_machine_env on import, as importing any module of AI-film-studio did)

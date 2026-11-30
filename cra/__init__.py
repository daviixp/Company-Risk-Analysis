"""Company Risk Analyst: evidence-backed annual financial screening from SEC XBRL data.

The calculation layer (extraction, metrics, rules, memo) never imports a web framework or an LLM client.
`api/` serves it and `web/` renders it; `cra.ai` only explains results that were already computed and verified here.
"""

# Bump when a selection rule, formula, or rule definition changes; exported with every analysis bundle.
METHODOLOGY_VERSION = "1.1.0"

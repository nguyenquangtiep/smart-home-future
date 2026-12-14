"""Identifier of a home that was removed from the product and must not become active again.

``home-living`` was the Living Home (a simulated two-storey house), removed with its code. Rows for
it may still exist in a database written before the removal. They are never deleted or rewritten:
the application only leaves them out of the active configuration, the membership lookup and the
session response.
"""

RETIRED_HOME_ID = "home-living"

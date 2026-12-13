"""HTTP routes, one Blueprint per module (build contract section 2).

Blueprints are registered without a URL prefix: every route spells out its full path
("/api/family", "/auth/login"), so a grep for a path finds its handler.
"""

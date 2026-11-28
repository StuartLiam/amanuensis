"""Clients for the two engines /task can lean on, Treatise (conventions) and
Atelier (design work). Both are optional: every call returns None when the
engine is missing, fails, or prints something unparseable, and never raises."""

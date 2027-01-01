class NotFoundError(Exception):
    """Die angeforderte Ressource wurde nicht gefunden."""


class ConflictError(Exception):
    """Die Aktion verstößt gegen eine Eindeutigkeits- oder Zustandsbedingung."""


class ServiceUnavailableError(Exception):
    """Eine benötigte Komponente ist vorübergehend nicht erreichbar."""

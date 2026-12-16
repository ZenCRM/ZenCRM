"""Generic catalog metadata; applications are installed explicitly."""
ALL_USERS = 'all-active-users'
BUNDLED = {}


def bundled_metadata(app):
    return {'bundled': False, 'publisher': '', 'category': 'Integracje', 'badge': 'AP'}


def seed_bundled():
    # Startup never installs applications or changes administrator decisions.
    return None

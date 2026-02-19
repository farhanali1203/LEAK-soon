"""
WSGI entry point for Link Bypass API
Developer: @FarhanXMods
"""

from app import app

# For Gunicorn/uWSGI production servers
application = app

if __name__ == '__main__':
    # Run locally for testing
    app.run(
        host='0.0.0.0',
        port=5000,
        debug=True
    )
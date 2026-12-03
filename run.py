from app import create_app

app = create_app()

if __name__ == "__main__":
    # Development server only. Use gunicorn in production: gunicorn run:app
    app.run(debug=app.config.get("DEBUG", False))

import os
from datetime import timedelta

import click

from .extensions import db
from .models import ROLE_SUPER_ADMIN, Conversation, User
from .models.base import utcnow
from .services.auth_service import ensure_roles, get_role
from .utils.validation import password_problem, valid_email


def register_cli(app):
    @app.cli.command("init-db")
    def init_db():
        """Create tables directly (quick start). For real deployments use `flask db upgrade`."""
        db.create_all()
        ensure_roles()
        click.echo("Tables created and roles added.")

    @app.cli.command("create-admin")
    @click.option("--email", default=lambda: os.environ.get("ADMIN_EMAIL"))
    @click.option("--name", default=lambda: os.environ.get("ADMIN_NAME", "Studio Owner"))
    @click.option("--password", default=lambda: os.environ.get("ADMIN_PASSWORD"))
    def create_admin(email, name, password):
        """Create (or promote) a Super Admin."""
        email = email or click.prompt("Email")
        clean = valid_email(email)
        if not clean:
            raise click.ClickException("That email isn't valid.")
        existing = User.query.filter_by(email=clean).first()
        if existing:
            existing.roles = [get_role(ROLE_SUPER_ADMIN)]
            existing.is_active_account = True
            db.session.commit()
            click.echo(f"{clean} already existed and is now a Super Admin.")
            return
        password = password or click.prompt("Password", hide_input=True, confirmation_prompt=True)
        problem = password_problem(password)
        if problem:
            raise click.ClickException(problem)
        user = User(full_name=name, email=clean, email_verified=True)
        user.set_password(password)
        user.roles.append(get_role(ROLE_SUPER_ADMIN))
        db.session.add(user)
        db.session.commit()
        click.echo(f"Super Admin created: {clean}")

    @app.cli.command("seed")
    def seed():
        """Add sample categories, services, projects, FAQs and pricing (only fills empty tables)."""
        from . import seed as seeder

        from . import photos

        db.create_all()
        click.echo("Downloading sample photos (needs internet, skipped ones fall back to drawings)...")
        photos.fetch_all(app.config["UPLOAD_FOLDER"], click.echo)
        created = seeder.run(app)
        click.echo("Added: " + ", ".join(created) if created else "Nothing to add, tables already have data.")
        click.echo("All of it is placeholder content. Replace it in the admin panel.")

    @app.cli.command("clear-samples")
    def clear_samples():
        """Remove the fake testimonials and team members that older seeds created."""
        from . import seed as seeder

        click.echo(f"Removed {seeder.clear_samples()} sample rows.")

    @app.cli.command("use-photos")
    def use_photos():
        """Swap the drawn sample images for real photos on an already-seeded database."""
        from . import photos
        from . import seed as seeder

        have = photos.fetch_all(app.config["UPLOAD_FOLDER"], click.echo)
        if not have:
            raise click.ClickException("No photos could be downloaded. Check your internet connection and try again.")
        click.echo(f"Updated {seeder.swap_in_photos(app)} images.")

    @app.cli.command("purge-deleted")
    def purge_deleted():
        """Permanently remove conversations that were deleted longer ago than the retention period."""
        cutoff = utcnow() - timedelta(days=app.config["DELETED_RETENTION_DAYS"])
        old = Conversation.query.filter(Conversation.deleted_at.isnot(None), Conversation.deleted_at < cutoff).all()
        for convo in old:
            db.session.delete(convo)
        db.session.commit()
        click.echo(f"Purged {len(old)} conversation(s).")

from whitenoise.storage import CompressedManifestStaticFilesStorage as WhiteNoiseStorage


class CompressedManifestStaticFilesStorage(WhiteNoiseStorage):
    """WhiteNoise's hashed storage, with a fallback before collectstatic runs.

    Production images collect static files at build time, so the manifest always
    exists there and every URL is hashed. Tests and fresh checkouts have no
    manifest; returning the original name keeps pages renderable instead of
    raising ``Missing staticfiles manifest entry`` before anything is served.
    """

    def stored_name(self, name):
        if not self.hashed_files:
            return self.clean_name(name)
        return super().stored_name(name)

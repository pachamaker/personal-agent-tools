"""Shared patterns for offline checks and local warnings."""
import re

# Scan paths and content. Use synthetic fragments in tests so fixtures can ship.
PRIVATE_MARKERS = re.compile(
    r'github_pat_[A-Za-z0-9_]{20,}|gh[pousr]_[A-Za-z0-9]{20,}|'
    r'AKIA[A-Z0-9]{16}|xox[baprs]-[A-Za-z0-9-]{12,}|'
    r'(?i:https?://[^/?#\s]*?\.(?:internal|corp|local)\.?(?![\w.-])|'
    r'https?://[^/\s:@]+:[^/\s@]+@|[a-z]:\\Users\\[^\\\s]+|'
    r'bearer\s+[a-z0-9._~-]{20,}|sk-[a-z0-9_-]{20,})'
)


PERSONAL = re.compile(r'(?<![\w.+-])[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}|/(?:Users|home)/[^\s]+|sk-[A-Za-z0-9]{20,}|-----BEGIN (?:RSA |OPENSSH |EC )?PRIVATE KEY|pluginrel_[a-z0-9]+|plugins_[a-z0-9]{20,}')

"""Summary of one export, shown in the UI and returned by the API."""

from dataclasses import dataclass, field


# Counted kinds listed in the summary, in this order.
SUMMARY_KINDS = ("meshes", "curves", "materials", "node_groups", "images", "armatures", "actions")


@dataclass
class ExportReport:
    counts: dict = field(default_factory=dict)
    vertices: int = 0
    faces: int = 0
    warnings: list = field(default_factory=list)
    size_bytes: int = 0
    seconds: float = 0.0

    def count(self, kind, amount=1):
        self.counts[kind] = self.counts.get(kind, 0) + amount

    def warn(self, message):
        if message not in self.warnings:
            self.warnings.append(message)

    @property
    def objects(self):
        return self.counts.get("objects", 0)

    def summary_parts(self):
        """``[(template, amount)]``, e.g. ``("%d objects", 23)``; templates are translatable."""
        parts = [("%d objects", self.objects)]
        for kind in SUMMARY_KINDS:
            amount = self.counts.get(kind)
            if amount:
                parts.append(("%d " + kind.replace("_", " "), amount))
        if self.vertices:
            parts.append(("%d verts", self.vertices))
        return parts

    def summary(self):
        return ", ".join(template % amount for template, amount in self.summary_parts())

    def size_text(self):
        size = float(self.size_bytes)
        for unit in ("B", "KB", "MB"):
            if size < 1024 or unit == "MB":
                return ("%d %s" if unit == "B" else "%.1f %s") % (size, unit)
            size /= 1024.0
        return "%d B" % self.size_bytes

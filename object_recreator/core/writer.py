"""Collects the lines of the generated script."""

INDENT = "    "


class ScriptWriter:
    def __init__(self):
        self.lines = []
        self.depth = 0
        self.steps = []  # (label, function name) in run order
        self._names = set()

    @property
    def indent(self):
        return INDENT * self.depth

    def line(self, text=""):
        if not text:
            self.lines.append("")
            return
        # Multi-line values (wrapped arrays) keep their own inner indentation.
        self.lines.append(self.indent + text)

    def blank(self, count=1):
        for _ in range(count):
            self.lines.append("")

    def comment(self, text):
        for part in text.splitlines() or [""]:
            self.line("# " + part if part else "#")

    def section(self, title):
        self.blank(2)
        self.line("# " + "=" * 74)
        self.line("# " + title)
        self.line("# " + "=" * 74)

    def unique_name(self, base):
        safe = "".join(ch if ch.isalnum() else "_" for ch in base).strip("_").lower() or "item"
        if safe[0].isdigit():
            safe = "_" + safe
        name = safe[:48]
        counter = 1
        while name in self._names:
            counter += 1
            name = "%s_%d" % (safe[:44], counter)
        self._names.add(name)
        return name

    def begin_step(self, label, base_name):
        """Start a function that becomes one step of the recreation."""
        name = "build_" + self.unique_name(base_name)
        self.blank(2)
        self.line("def %s():" % name)
        self.depth += 1
        self.line('"""%s"""' % label.replace('"""', "'''").replace("\\", "/"))
        self.steps.append((label, name))
        return name

    def end_step(self):
        self.depth -= 1

    def text(self):
        return "\n".join(self.lines) + "\n"

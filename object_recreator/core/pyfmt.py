"""Turn Blender/Python values into Python source literals."""

import math

# Width at which long literal lists wrap in readable mode.
WRAP_WIDTH = 100


class Literal:
    """A piece of code that is written as-is (for example ``_ref(...)``)."""

    __slots__ = ("code",)

    def __init__(self, code):
        self.code = code

    def __repr__(self):
        return self.code


class Formatter:
    def __init__(self, precision=0):
        # precision 0 means "exact": repr() round-trips every float.
        self.precision = precision

    def float(self, value):
        value = float(value)
        if math.isnan(value):
            return "float('nan')"
        if math.isinf(value):
            return "float('inf')" if value > 0 else "float('-inf')"
        if self.precision:
            value = round(value, self.precision)
            if value == 0:
                value = 0.0  # avoid "-0.0"
        return repr(value)

    def value(self, value):
        """Return Python source for ``value``; raises TypeError if unsupported."""
        if isinstance(value, Literal):
            return value.code
        if value is None or isinstance(value, bool):
            return repr(value)
        if isinstance(value, int):
            return repr(value)
        if isinstance(value, float):
            return self.float(value)
        if isinstance(value, str):
            return repr(value)
        if isinstance(value, (bytes, bytearray)):
            return repr(bytes(value))
        if isinstance(value, dict):
            return "{" + ", ".join(
                "%s: %s" % (self.value(key), self.value(item)) for key, item in value.items()) + "}"
        if isinstance(value, (set, frozenset)):
            if not value:
                return "set()"
            return "{" + ", ".join(self.value(item) for item in sorted(value, key=str)) + "}"
        if isinstance(value, list):
            return "[" + ", ".join(self.value(item) for item in value) + "]"
        if type(value).__name__ == "Matrix":
            # RNA matrices are column-major: a nested tuple would be transposed,
            # so matrices are always rebuilt through mathutils.Matrix.
            return "Matrix(%s)" % self.value(tuple(tuple(row) for row in value))
        if hasattr(value, "to_list") and callable(value.to_list):  # IDPropertyArray
            return self.value(value.to_list())
        if hasattr(value, "to_dict") and callable(value.to_dict):  # IDPropertyGroup
            return self.value(value.to_dict())
        # tuples, mathutils types (Vector, Color, Euler, Quaternion, Matrix), bpy arrays
        try:
            items = list(value)
        except TypeError:
            raise TypeError("cannot format %r" % type(value))
        inner = ", ".join(self.value(item) for item in items)
        return "(" + inner + ("," if len(items) == 1 else "") + ")"

    def flat_list(self, values, typecode, indent):
        """Readable list literal, wrapped over several lines when long."""
        if typecode == "f":
            tokens = [self.float(item) for item in values]
        else:
            tokens = [str(int(item)) for item in values]
        return wrap_tokens(tokens, "[", "]", indent)


def wrap_tokens(tokens, opening, closing, indent):
    single = opening + ", ".join(tokens) + closing
    if len(single) + len(indent) <= WRAP_WIDTH:
        return single
    lines = []
    current = ""
    inner_indent = indent + "    "
    for token in tokens:
        piece = token + ", "
        if current and len(inner_indent) + len(current) + len(piece) > WRAP_WIDTH:
            lines.append(inner_indent + current.rstrip())
            current = ""
        current += piece
    if current:
        lines.append(inner_indent + current.rstrip())
    return opening + "\n" + "\n".join(lines) + "\n" + indent + closing

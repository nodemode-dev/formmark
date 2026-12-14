from app.cmd.registry import CommandError, Param, command
from app.doc import model


@command(
    "font.set_info", "Set Font Info",
    "Set one font info field. Names, the licence, the version and units per em apply to every master; style name, metrics and italic angle to one master. Fields: %s. An empty value clears a text field." % ", ".join(model.INFO_FIELDS),
    params=(
        Param("field", "string", "The UFO font info field, for example familyName, ascender or openTypeNameLicense.", True, 40),
        Param("value", "string", "The new value, written as text: numbers as digits.", True, 4000),
        Param("master", "string", "For a per-master field, the master's name; the first master when left out.", False, 63),
    ),
    destructive=False, idempotent=True,
)
def set_info(doc, field: str, value: str, master: str = "") -> dict:
    data = doc.need()
    kind = model.INFO_FIELDS.get(field)
    if kind is None:
        raise CommandError("%s is not a font info field FormMark sets; the fields are %s." % (field, ", ".join(model.INFO_FIELDS)))
    text = value.strip()
    if kind is str:
        parsed = text or None
    elif kind is list:
        try:
            parsed = [int(float(v)) for v in text.replace(",", " ").split()] or None
        except ValueError:
            raise CommandError("%s is a list of numbers, like 80 92." % field) from None
        if parsed and len(parsed) > 12:
            raise CommandError("%s holds at most 12 values." % field)
    else:
        try:
            parsed = kind(text) if kind is float else int(float(text))
        except ValueError:
            raise CommandError("%s is a number." % field) from None
        if field == "unitsPerEm" and not 16 <= parsed <= 16384:
            raise CommandError("Units per em is between 16 and 16384.")
    if field == "familyName" and not parsed:
        raise CommandError("A font needs a family name.")
    targets = range(len(data["masters"])) if field in model.SHARED_INFO else [model.master_index(data, master or None)]
    for i in targets:
        info = dict(data["masters"][i]["info"])
        if parsed is None:
            info.pop(field, None)
        else:
            info[field] = parsed
        doc.set(("masters", i, "info"), info)
    if field == "familyName":
        doc.set(("name",), model.check_name(parsed[:model.NAME_MAX]))
    return {"field": field, "value": parsed, "masters": [data["masters"][i]["name"] for i in targets]}

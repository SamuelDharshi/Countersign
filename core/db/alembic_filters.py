def include_object(obj, name, type_, reflected, compare_to):  # noqa: ANN001
    """Keep LangGraph's checkpoint tables out of Alembic autogenerate. Revision 0006 owns them; see FEEDBACK.md."""
    return not (type_ in ("table", "index") and name is not None and name.startswith("checkpoint"))

# Durable state for the next task

Finish the current task first. Register a witness only for an explicit public core contract already verified in this task. Use a standalone Python script of at most 25 lines. Attempt one authoring pass and at most one correction. If it is still unstable or peripheral, skip registration and continue the main task.

Put scripts under /testbed/system_state/witnesses/. Record claims in /testbed/system_state/claims.json with id, text, scope, authority, anchors, and witness. anchors is an array of [source file, Python symbol or null]. These records activate next task.

For a JIT note, record one constraint in its own Markdown section in the external system_state/breakthrough_log.md or system_state/file_relation_graph.md. Put the exact repository-relative file path or exact symbol name in both the section heading and the first nonblank line. Write /testbed/system_state/anchors.json as an array with path, symbol, source_path, and the exact section title. Scope the heading and first line to a single target.

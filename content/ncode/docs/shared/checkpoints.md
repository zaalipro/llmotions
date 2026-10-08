### Checkpoints

Right before an agent changes a file with a file tool, {{product}} saves the file's previous content. If the file did not exist yet, it records that, so restoring deletes the new file again. Rewinding to an earlier turn restores every file that turn and the turns after it changed.

What a checkpoint does not cover:

- changes made by shell commands the agent ran (a formatter, a code generator, `git checkout`, `rm`): only file-tool writes are snapshotted;
- anything outside the project folder.

Restoring files and taking the conversation back are separate steps. The desktop app's rewind restores files, keeps every message and adds a note to the conversation; the ncode terminal's `/rewind` can also fold the later turns away (kept in the database, no longer read by the model).

<!-- source: D:lib/swarm_code/checkpoints.ex:1-16,577-583, D:lib/swarm_code/tools.ex:12-36, D:lib/swarm_code_web/components/chat.ex:63 -->

"""Project Memory System tools: engine (pms.engine), layouts (pms.layouts), migration steps (pms.migrations)."""
TOOL_VERSION = "4.2.0"   # tests: equals the skill heading
SKILL_NAME = "project-memory-system"   # tests: equals the skill folder and its frontmatter name
CHANNEL_STEP_FROM = "project-memory-system-beta"   # the only skill whose projects the channel step moves here (14.7)
# Migration steps read the skill name and version from here, so a step file never changes when the
# version does and can be frozen at its first use (D-055).

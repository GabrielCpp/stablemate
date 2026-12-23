{% if has_skill("root-cause") %}

Before you change code for a red case or a red gate, load {{ skill_command("root-cause") }} and write
its chain for the fix you propose. Fixes whose chains meet are one change. The chain finds the
place to fix. The cases still bound what you build, so a prevention that reaches past them is a
line in `notes` and no code. Put each chain in `notes` in a few lines. A mechanical finding, such
as a format or an unused import, needs none.
{% endif %}

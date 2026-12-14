# Asset format notes (P0 reconnaissance)

> Scope: what the openJiuwen Agentic Hub actually accepts when publishing an asset.
> Method: read-only inspection of the Hub publish dialog while signed in (2026-12-14).
> No asset was submitted during inspection.

## 1. Publish dialog (Hub web entry)

| Item | Observed |
|---|---|
| Form title | "发布 Swarm Skill" |
| Publish form hint | Fill metadata, upload a PNG icon and a directory that **must contain a root `SKILL.md`**; the platform generates `plugin.yaml` and packages it as `.zip`. |
| Asset type dropdown | 8 options: Swarm Skill (default), Skill, 插件 (Plugin), 连接器 (Connector), 专家 (Expert), 专家团 (Expert team), 系统插件 (System plugin), 应用 (Application) |
| Required fields | package name (`my-demo-swarmskill` style), version (`1.0.0`), display name |
| Optional fields | publish type, visibility (public / private), related Swarm Skill, description (falls back to `description` in `SKILL.md`), tags, asset directory, PNG icon, version notes, force overwrite |
| Icon | PNG, ≤ 5MB (512×512 recommended) |
| Checksum | SHA-256 is computed by the platform after packaging (read-only, 64 lowercase hex) |

## 2. Consequences for this repository

1. **One shared directory skeleton** for all three assets: root `SKILL.md` + source + examples + tests. The asset type is chosen at publish time, not encoded in the directory layout.
2. **No hand-written `connector.json` or `plugin.json`.** The platform generates `plugin.yaml`; inventing manifest fields would diverge from what the Hub produces.
3. Publishing can start as **private** for acceptance, then switch to public once the secrecy review and repository visibility are done.
4. The three assets map to: connector → `连接器`, skill → `Skill`, plugin → `插件`.

## 3. Still to verify (during P5 assembly)

- Whether non-Swarm-Skill types (Connector / Plugin) also require a root `SKILL.md`.
- Whether the WorkSwarm desktop client and the Hub web form use the same field set.

## 4. Minimal metadata checklist per asset

- [ ] root `SKILL.md` with YAML frontmatter (name, description, version, author, tags)
- [ ] `README.md` with usage, example input/output, known limitations
- [ ] `examples/` with synthetic input and expected output
- [ ] `tests/` runnable offline (no network, no real credentials)
- [ ] PNG icon ≤ 5MB
- [ ] `NOTICE` and license pointer

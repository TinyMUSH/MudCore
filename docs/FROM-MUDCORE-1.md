# From MudCore 1.4

## The Server Does It Now

| MudCore 1.4 | TinyMUSH 4 |
|---|---|
| `+mail` and its commands | the module `mail`: `@mail`, `-<text>` |
| `+bb...` | the module `bbs`: `@bblist`, `@bbread`, `@bbpost`... |
| `+chat`, `=`, and the talk of the organizations | the module `comsys`: channels |
| Guests | `guest_char_num` and the other parameters of the guests |
| `+scan`, `+pairs`, `+grep`, `+lattr`, `+mvattr`, `+decompile` | `@sweep`, `@edit`, `grep()`, `lattr()`, `@mvattr`, `@decompile` |
| `+check`, `+size`, `+uptime`, `+margins` | `@warnings`, `objmem()`, `starttime()`, `wrap()` |
| `+boot`, `+selfboot`, `+savemotd` | `@boot`, `@motd` |
| Login Monitoring | the flag `WATCHER` |
| The editor `+ed` | the web client and the editors of the clients |

## What Changed

All the commands now begin with `$`. The names that begin with `+` are free for the other commands of your game.

| MudCore 1.4 | MudCore 2 |
|---|---|
| `tt`, `places`, `join`, `depart` | `$tt`, `$places`, `$join`, `$depart` |
| `update <place>/name=...` | `$place/add`, `$place/remove` |
| `+help` | `$help`. `+help` is free for the files of the server |
| `+lhelp`, `LH_*` | `$help here`, `HELP_*` on the place |
| `+ds save`, `+ds wear`... | `$ds/save`, `$ds/wear`... |
| `+org/...`, `+roster`, `+rwho` | `$group/...`, `$group`, `$gwho` |
| `&TN me=<name>` | `$name <name>` |
| `+go`, which teleported | `$path` and `$go` tell the way. They move nobody |
| `+watch on <place>` | not kept: see below |
| `+watch <player>` | new: be told when a player comes |
| `+room`, `META_OBJ`, `MNAME_*`, `MDESC_*`, `MPROP_*` | `$room`, `MODEL_ROOMS`, `RNAME_*`, `RDESC_*`, `LINK_*` |
| `+inspect`, `+comment` | `@wcheck` of the server, `$comment` |

Two things are gone without a replacement:

- **Watching a room from afar.** It put a listening object in the room. A channel does the same between people who agree.
- **The exits in the ten directions that lead nowhere.** `@dig` a real exit, with a lock and a `@fail`.

The data of MudCore 1.4 are not converted.

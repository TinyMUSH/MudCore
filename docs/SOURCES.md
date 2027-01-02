# Sources

`src/` has one file for each system, in the order of the numbers of their objects.

```
# A comment
@object way "Find your way"
@in master
@flags COMMANDS
@powers long_fingers
@parent system
&TITLE Find your way
&C_COMPASS $$compass:@pemit %#=[u(COMPASS,ulocal(#{core}/EXITS,%l))]
&COMPASS/visual
  [setq(0,ulocal(ARM,%0,1))]
  [center(%q0,64)]
```

- `@object <key> "<name>"` begins an object. The key is its name in the sources: `#{core}` becomes its number.
- `@type` is `thing` by default, or `room`, `exit` (with `@from` and `@link`), `player`. `@in` is `master` or `storage`. `@was` is its key in an older version. `@only new` is for the objects of a new game only. `@lock` is the lock that the children inherit.
- `&NAME/visual value` is an attribute with a flag. The lines that follow, with spaces before them, are glued without a space. Use `%b` for a space at the end of a line.
- `&NAME` without a value is a place for data, such as a list of groups. An update keeps what it holds.
- The pages `HELP_<NAME>` are glued with `|`: the command, its summary, then the paragraphs. They are never evaluated.

`python3 build.py check` finds the mistakes that can be seen without a game. `python3 tests/run.py <game directory>` plays all the commands in two private games.

## Rules

- **No wizard.** A system does what its owner can do, with `long_fingers` at most. The only exception is the mover of `62-stage.mush`, with `tel_anything`: it has no command, and its `CARRY` is not visual. Call it only for a player who asked to move, and never with a player or a room that somebody else chose for them.
- **The text of a player is never evaluated.** Use `%0` and `%i0`, not `##` nor `#$`, which put the text in the code before it runs. Store with `set()`.
- **The data are on the object of the system**, in `D<letter>_<number>_<creation>`: `u(#{core}/ID,<object>)` gives the end of this name. A number is used again after `@destroy`, so the date of creation is needed. The parent of the systems erases once a week the data of what no longer exists.
- **Do not do again what the server does.** Look in `help commands list` and `help function list` first.
- A command begins with `$`, and has a page in `$help` and a scene in the tests.
- The registers `%q0` to `%q9` are shared by the functions called with `u()`. Use `ulocal()` if you need yours after the call.

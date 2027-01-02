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
- The pages `HELP_<NAME>` are glued with `|`: the command, its summary, then the paragraphs. They are never evaluated. An attribute `HELP_<NAME>` without a `|` is not a page, and is not shown.

`python3 build.py check` finds the mistakes that can be seen without a game. `python3 tests/run.py <game directory>` plays all the commands in two private games.

## Rules

- **No wizard.** A system does what its owner can do, with `long_fingers` at most. The only exception is the mover of `62-stage.mush`, with `tel_anything`: it has no command, and its `CARRY` is not visual. Call it only for a player who asked to move, and never with a player or a room that somebody else chose for them.
- **The text of a player is never evaluated.** Use `%0` and `%i0`, not `##` nor `#$`, which put the text in the code before it runs. Store with `set()`.
- **The data are on the object of the system**, in `D<letter>_<number>_<creation>`: `u(#{core}/ID,<object>)` gives the end of this name. A number is used again after `@destroy`, so the date of creation is needed. The parent of the systems erases once a week the data of what no longer exists. `D<letter>_` and a number is thus for the data only.
- **A system that needs a clock** has `EVERY`, as `@cron` wants it, and `TICK`. The `STARTUP` of the parent of the systems begins them all: the server does not run a `STARTUP` that is inherited.
- **Do not do again what the server does.** Look in `help commands list` and `help function list` first.
- A command begins with `$`, and has a page in `$help` and a scene in the tests.
- A command has 2500 functions at most. Give a limit to each list, and measure the full list in the tests, as they do for the calendar.
- Inside `ifelse()` and `switch()`, a regular expression loses its `\`. Put it in an attribute of its own.
- The registers `%q0` to `%q9` are shared by the functions called with `u()`. Use `ulocal()` if you need yours after the call.

## The Look

All the systems must look like one program. The library, `10-core.mush`, draws the screens and has the sentences that come back. `build.py check` refuses a system that does it by itself, and the scene "the same look" of the tests measures the lists.

| To show | Use | Result |
|---|---|---|
| A list, or a page | `u(#{core}/SCREEN,<title>,<lines>,<text if there is none>,<advice>)` | The title, the lines, the closing line, then the advice |
| The names of the columns | `u(#{core}/COLUMNS,<text>)` | `  Name                  Rank` |
| A label and its value | `u(#{core}/FIELD,<label>,<value>)` | `  Plan:       I look for a crew.` |
| An advice | `u(#{core}/TIP,<To do this>,<command>)` | `To see one: $group <group>` |
| A command in a sentence | `u(#{core}/KEY,<command>)` | The command, in the color of the commands |
| Something that does not exist | `u(#{core}/NO_SUCH,<what>,<name>,<command of the list>)` | `There is no group "x". To see them: $groups` |
| A refusal | `u(#{core}/NOT_YOURS)`, `u(#{core}/NOT_STAFF)`, `u(#{core}/WHO_IS)` | `This room is not yours.` |

```
--=[ Groups ]=----------------------------------------------------------------
  Name                  Title                                 Members
  eagles                Pilots                                      1
------------------------------------------------------------------------------
To see one: $group <group>
```

- A line of a screen has at most 78 characters. Each line of a list begins with `%r` and two spaces. A mark, such as `*`, takes the place of these spaces.
- A list with several columns has their names. When the order counts, its lines have numbers: `  1. `.
- The text of a page of help, or of a group, has no margin.
- A list is a screen, even when it is empty. An answer of one line is a sentence, without a frame.
- A change is confirmed by what it is, what was done, and its name: `Place added: bench, with 1 seat.`
- An advice begins with what one wants to do, never with "Type" or "See".
- A command that needs more, typed alone, tells how to use it. Add it to `C_ALONE` of `20-help.mush` if nothing else answers.

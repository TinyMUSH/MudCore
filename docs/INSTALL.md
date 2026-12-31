# Installation

You need TinyMUSH 4.0.0.1542 or later, and Python 3.10 or later to build MudCore. The game itself does not need Python.

## A New Game

1. Install TinyMUSH, and do not start it yet.
2. Make the database. The command also writes the settings to use:

   ```bash
   python3 build.py flatfile mudcore.flat
   ```

3. In `configs/netmush.conf`, remove the line `helpfile +help plushelp`, which would hide the `+help` of MudCore. Add the settings of step 2 at the end.
4. From the directory of the game, load the database. **It replaces the database of this game:**

   ```bash
   ./netmush --load-flatfile /path/to/mudcore.flat
   ```

   The game then runs. The next times, `./netmush` is enough.
5. Log in as `Wizard`, with the password of a new TinyMUSH, `potrzebie`. **Change it at once** with `@password potrzebie=<new password>`, before anybody else can reach the game.
6. Type `home`: you are in the first room.

The character `MudCore` owns the objects. Nobody can log in with it.

## A Game That Exists

1. Choose who will own MudCore. This character must not be a wizard. It needs the power to build: `@power *Builder=builder`, `free_money` and `free_quota`.
2. Give this character the right to type many commands, or the installation takes about ten minutes. As #1: `@admin command_quota_increment=100`
3. Install. The connection is not encrypted: do it from the computer of the game.

   ```bash
   python3 build.py install localhost 6250 Builder
   ```

4. The installer prints the lines that a wizard must type: they put the commands in the master room, and give them the power `long_fingers`.
5. Remove `helpfile +help plushelp` from the configuration, and restart.
6. Put back the quota: `@admin command_quota_increment=1`

To update MudCore, take its new sources and do step 3 again. The installer finds its objects, changes their attributes, and keeps the data of the players. The attributes that you added are kept too, but not your changes in those of MudCore, except the colors if you set them in the sources.

The commands need a master room: see `wizhelp master_room`.

## The Parents

| To | Type |
|---|---|
| Show a room as MudCore does | `@parent here=<room parent>` |
| Let players speak under another name there | `@set here=SPEECHMOD` |
| Let `+path` pass through a room | `@set here=NAVIGABLE` |
| Say something else when there is no path from a room, for a lift or a ship | `&NO_PATH here=<text>`. `%0` is where the player wants to go |
| Show the exits around a compass, or in columns | `&EXITS_AS here=compass`, or `lines` |
| Change the words, the colors, how a person or an exit is shown | your own copy of `LABEL...`, `COLOR_...`, `SHOW_...` on the room, or on a parent between the two |
| Give an exit its messages | `@parent <exit>=<exit parent>` |
| Make a door with a lock | `@parent <exit>=<door parent>`, on both sides |

`@search name=MudCore` gives their numbers to their owner.

A command of the master room cannot look into the rooms of other owners. The room parent tells it what is there. Without this parent, `+view` does not find the things of the room, and `+shout`, `+compass` and `+knock` do not find its exits.

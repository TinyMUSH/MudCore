# Installation

You need TinyMUSH 4.0.0.1542 or later, and Python 3.10 or later to build MudCore. The game itself does not need Python.

## A New Game

1. Install TinyMUSH, and do not start it yet.
2. Make the database. The command also writes the settings to use:

   ```bash
   python3 build.py flatfile mudcore.flat
   ```

3. Add the settings of step 2 at the end of `configs/netmush.conf`.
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

4. The installer prints the lines that a wizard must type: they put the commands in the master room, and give them the power `long_fingers`. The mover also needs `tel_anything`: without it, `$ooc/go`, `$ic` and `$meet` move nobody, and the rest works.
5. Put back the quota: `@admin command_quota_increment=1`

To update MudCore, take its new sources and do step 3 again. The installer finds its objects, changes their attributes, and keeps the data of the players. The attributes that you added are kept too, but not your changes in those of MudCore, except the colors if you set them in the sources.

The commands need a master room: see `wizhelp master_room`.

## In Character and Out of Character

The place decides, and no flag does: a flag is wrong as soon as somebody goes elsewhere and forgets it. As long as nothing is marked, every place is in character, and the lists show nothing new.

1. In the room where one takes a break, a wizard types `$ooc/lounge`.
2. In the room where the play begins, `$ic/start`.
3. To mark other rooms: `$ooc/zone ooc` for all the zone of the room, `$ooc/mark ooc` for one room. The owner of a room can mark it.

`$ooc/go` and `$meet` do not move a player who is `FIXED`, and respect the `TportLock` of the room where they go and the `TeloutLock` of the one they leave. They do not need `JUMP_OK`. To keep visitors out of a room, lock it: `@lock/tport here=<who may come>`.

To see the flag `FIXED` of the players, MudCore needs the parameter `pub_flags`, which is on by default. Without it, it moves nobody.

## The Scenes, the Calendar and the Requests

- `$scene` adds a line to the description of a room, and `$turns` tells who waits to speak. Both need the room parent of MudCore.
- `$calendar` shows the hours of each player, if they told their zone with `$calendar/zone`. MudCore can also read the attribute `TZ` of a player, when it is visual.
- `$request` is private: its author and the staff read it, and the wizards, who can read everything. The staff is the list of `$staff/add`, and the wizards. **Before you update from an older version, look at this list with `$staff/all`**: those who are in it can now read the requests.

## The Parents

| To | Type |
|---|---|
| Show a room as MudCore does | `@parent here=<room parent>` |
| Let players speak under another name there, and count the turns for `$turns` | `@set here=SPEECHMOD` |
| Let `$path` pass through a room | `@set here=NAVIGABLE` |
| Say something else when there is no path from a room, for a lift or a ship | `&NO_PATH here=<text>`. `%0` is where the player wants to go |
| Show the exits around a compass, or in columns | `&EXITS_AS here=compass`, or `lines` |
| Change the words, the colors, how a person or an exit is shown | your own copy of `LABEL...`, `COLOR_...`, `SHOW_...` on the room, or on a parent between the two |
| Give an exit its messages | `@parent <exit>=<exit parent>` |
| Make a door with a lock | `@parent <exit>=<door parent>`, on both sides |

`@search name=MudCore` gives their numbers to their owner.

A command of the master room cannot look into the rooms of other owners. The room parent tells it what is there. Without this parent, `$view` does not find the things of the room, and `$shout`, `$compass` and `$knock` do not find its exits.

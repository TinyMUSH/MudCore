# MudCore 2

A starting game for [TinyMUSH 4](https://github.com/TinyMUSH/TinyMUSH): the commands, the parents and the first rooms that most games need, written in softcode. You can begin a new game with it, or add it to a game that exists.

It is a new writing of the MudCore of Lydia Leong, distributed with TinyMUSH 3. TinyMUSH 4 now does by itself a part of what MudCore 1 did: this part is gone. What remains uses the new functions of the server.

| System | Commands |
|---|---|
| Help of the game, of each place, and of the things | `$help`, `$help here`, `$help <thing>` |
| People | `$who`, `$where`, `$finger`, `$last` |
| Places in a room: tables, corners, reserved seats | `$places`, `$join`, `$tt`, `$depart` |
| Views and details | `$view`, `$detail` |
| Wardrobe: descriptions in pieces | `$ds` |
| Voices and names | `$mutter`, `$shout`, `$name` |
| Ways | `$compass`, `$path`, `$go` |
| Doors and keys | `$lock`, `$unlock`, `$knock`, `$keys` |
| In character or out of character, and a place to take a break | `$ooc`, `$ic` |
| Find a scene, and meet somebody | `$rp`, `$meet` |
| The scene as it is now, and whose turn it is | `$scene`, `$turns` |
| The calendar: events, who comes, in the time zone of each player | `$calendar` |
| Who can help, and what to ask them | `$staff`, `$request`, `$requests` |
| Groups of players | `$groups`, `$group`, `$gwho` |
| Zones, one inside another, with their members and ranks | `$zones`, `$zone`, `$roster`, `$ranks`, `$rank` |
| Friends, and the usual hours of the game | `$watch`, `$online` |
| Life of the places | `$ambience` |
| Comments for the builders | `$comment`, `$comments` |
| Rooms that exist only while somebody is there | `$room` |

There are also parents for the rooms, the exits and the doors, and an arrival hall where new players describe themselves.

**No object of MudCore is a wizard.** They belong to an ordinary character, and those with commands only have the power `long_fingers`, to answer players in other rooms. One more object, the mover, has no command and has the power `tel_anything`: it takes a player elsewhere when this player asked for it. The data of the players are kept on the objects of MudCore.

## Start

```bash
python3 build.py flatfile mudcore.flat                      # a new game
python3 build.py install my.game.address 6250 Builder       # a game that exists
```

[INSTALL.md](docs/INSTALL.md) has the rest: the settings, and what a wizard must type.

- [FROM-MUDCORE-1.md](docs/FROM-MUDCORE-1.md): where each command of MudCore 1.4 went
- [SOURCES.md](docs/SOURCES.md): how to change MudCore, and its rules

## License

MudCore is Copyright (C) 1995-2004 by Lydia Leong. [LICENSE](LICENSE) is her notice: free to copy, use and change, not for profit, and the page of credits, now `$help mudcore`, must remain.

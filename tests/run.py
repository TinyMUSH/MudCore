#!/usr/bin/env python3
"""
Test MudCore in a new game: tests/run.py GAME_DIRECTORY [--port 21600]

GAME_DIRECTORY has an installed TinyMUSH 4. It is copied, never changed.

The games of the test have a known password. On Linux, they run in a network of
their own, with the command unshare. Elsewhere, nobody else must reach the ports.
"""

import argparse
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import time

sys.dont_write_bytecode = True
ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import build  # noqa: E402

PASSWORD = "potrzebie1"


class Failure(Exception):
    pass


class Player(build.Game):
    """A player who can check what they see."""

    def __init__(self, *args):
        self.history = []
        super().__init__(*args)

    def command(self, text):
        lines = super().command(text)
        self.history += lines
        return lines

    def see(self, command, *wanted, no=()):
        """Run a command: its answer must have these texts, by regular expressions, and none of the others."""
        end = time.monotonic() + 3

        text = "\n".join(self.command(command))

        # The answer of a command of MudCore comes from the queue
        while not all(re.search(one, text) for one in wanted) and time.monotonic() < end:
            time.sleep(0.03)
            text += "\n" + "\n".join(self.command("@@"))

        for one in wanted:
            if not re.search(one, text):
                raise Failure(f"{command!r}: no {one!r} in:\n{text}")

        for one in no:
            if re.search(one, text):
                raise Failure(f"{command!r}: {one!r} in:\n{text}")

        return text


def start(source, port, folder, flat=None, settings=""):
    """Start a copy of the game."""
    game = folder / "game"
    shutil.copytree(source, game, symlinks=True, ignore=shutil.ignore_patterns("backups", "logs", "db", "*.sock", "*.pid"))

    for name in ("backups", "logs", "db"):
        (game / name).mkdir()

    text = (game / "configs/netmush.conf").read_text()
    text = re.sub(r"(?m)^(port|ipv6|module|\w+_port)\b.*$", "", text.replace(str(source), str(game)))
    (game / "configs/netmush.conf").write_text(f"{text}\nport {port}\nplayer_queue_limit 1000\ncommand_quota_max 100000\ncommand_quota_increment 100000\n{settings}\n")
    command = ["./netmush", "-d"] + (["--load-flatfile", str(flat)] if flat else []) + ["configs/netmush.conf"]
    server = subprocess.Popen(command, cwd=game, stdin=subprocess.DEVNULL, stdout=open(folder / "log", "w"), stderr=subprocess.STDOUT)

    for _ in range(100):
        try:
            return server, Player("127.0.0.1", port, "Wizard", "potrzebie")
        except (ConnectionRefusedError, SystemExit):
            time.sleep(0.1)

            if server.poll() is not None:
                break

    sys.exit((folder / "log").read_text()[-2000:])


def scenes(wizard, port, number):
    """What the players do. number() gives the dbref of an object of MudCore."""
    for name in ("Joe", "Ann"):
        wizard.see(f"@pcreate {name}={PASSWORD}", "created")

    joe, ann = (Player("127.0.0.1", port, name, PASSWORD) for name in ("Joe", "Ann"))
    room = wizard.value("create(Bar,10,r)")
    wizard.command(f"@parent {room}={number('room_parent')}")
    wizard.command(f"@set {room}=NAVIGABLE")
    wizard.command(f"@set {room}=SPEECHMOD")
    wizard.command(f"@chown {room}=*Joe")

    yield "help"
    joe.see("$help", "Wardrobe", "Doors", r"\$where, \$finger", r"\$group/add")
    joe.see("$help who", r"\$who\n", "connected")
    joe.see("$help mudcore", "Lydia Leong")
    joe.see("$help nothing at all", "no page")
    joe.see("$help place", "Several pages")
    joe.see("$help $group/add", r"Help: \$group/add")
    joe.see("$help ds", r"Help: \$ds")
    joe.see("$help help", r"<how>\|knock at the door\|Any")
    joe.see("$help $group/join", r"Help: \$groups")
    # Each name of the list opens its page
    code = number("help")
    for label in joe.value(f"iter(get({number('core')}/SYSTEMS),iter(lattr(%i0/HELP_*),u({code}/LABEL,get(%i1/%i0),%i0),%b,|),%b,|)").split("|"):
        if label:
            joe.see(f"$help {label}", "Help: " + re.escape(label) + r" \]=")

    # The server stops at 2500 functions in one command, and a game adds its own pages
    cost = wizard.value(f"setq(0,u({code}/INDEX))][fcount()")

    if not cost.isdecimal() or int(cost) > 1800:
        raise Failure(f"too many functions for the list of $help: {cost}")

    print(f"    functions used by $help: {cost}")

    yield "people"
    joe.see("$who", "Joe", "Ann", r"\d players connected")
    joe.see("$who a", "Ann", no=[r"\nJoe"])
    joe.see("$finger/set plan=I look, for; [add(1,1)] crews", r"Field saved: Plan\.")
    ann.see("$finger joe", "Connected for", "2 crews")
    joe.see("$finger/set secret=x", "There is no")
    joe.see("$finger/clear plan", r"Field removed: Plan\.")
    ann.see("$finger joe", "Connected for", no=["crews"])
    ann.see("$last wizard", "Wizard: Connected")
    ann.see("$where joe", "Joe is in")
    wizard.command(f"@tel *Joe={room}")
    joe.see("@set me=UNFINDABLE", "Set")
    ann.see("$where joe", "does not say where")
    joe.see("@set me=!UNFINDABLE", "Cleared")

    for player in (joe, ann, wizard):
        wizard.command(f"@tel {player.value('num(me)')}={room}")

    joe.command("look")

    yield "help of a place"
    joe.command("&HELP_TAP here=tap|open the tap")
    ann.see("$help here", "no command of its own")
    joe.command("@set here/HELP_TAP=visual")
    ann.see("$help here", "open the tap")
    ann.see("$help tap", "open the tap")
    common = wizard.value("create(Bar Parent,10)")
    wizard.command(f"@parent {common}={number('room_parent')}")
    wizard.command(f"&HELP_SONG {common}=song|sing")
    wizard.command(f"@set {common}=VISUAL")
    wizard.command(f"@set {common}=PARENT_OK")
    joe.command(f"@parent here={common}")
    ann.see("$help here", "sing", "open the tap")
    wizard.command(f"&COMMON_PAGES {common}=In every bar")
    ann.see("$help here", "open the tap", no=["sing"])
    ann.see("$help", r"In every bar +song", r"Doors +\$knock")

    ann.see("$help $who", r"Help: \$who")
    ann.see("+who", "Huh")
    joe.command("@create Old Bell")
    joe.command("&HELP Old Bell=Ring it with: ring [add(1,1)]|Once is enough")
    joe.see("$help old bell", "Nobody has written", "HELP=visual")
    joe.command("@set Old Bell/HELP=visual")
    joe.see("$help old bell", r"--=\[ Old Bell \]=", r"ring \[add\(1,1\)\]", "\nOnce is enough")
    ann.see("$help bell", "no page about")
    joe.command("drop Old Bell")
    joe.command("@set Old Bell/HELP=!visual")
    ann.see("$help bell", "Nobody has written how to use this: Old Bell", no=["visual"])
    joe.command("@set Old Bell/HELP=visual")
    ann.see("$help bell", "Once is enough")
    joe.command("&HELP_RING Old Bell=ring bell|make a loud sound")
    joe.command("@set Old Bell/HELP_RING=visual")
    joe.see("$help bell", "Once is enough", "ring bell +make a loud sound")
    joe.see("$help ring", "make a loud sound")
    # An attribute without a bar is not a page, whatever its name
    joe.command("&HELP_TXT Old Bell=I can report on many things.")
    joe.command("@set Old Bell/HELP_TXT=visual")
    joe.command("@create Old Lamp")
    joe.command("&HELP_TXT Old Lamp=I give light.")
    joe.command("@set Old Lamp/HELP_TXT=visual")
    joe.command("drop Old Lamp")
    ann.command("@@")
    ann.see("$help here", "ring bell +make a loud sound", no=["I can report", "I give light", "Old Lamp"])
    ann.see("$help bell", "ring bell +make a loud sound", no=["I can report"])
    ann.see("$help txt", "no page about", no=["I can report"])
    ann.see("$help lamp", "Nobody has written how to use this: Old Lamp")
    wizard.command(f"&HELP_TXT {common}=No page either")
    ann.see("$help", r"In every bar +song *\n")
    joe.command("@destroy/instant Old Lamp")
    ann.see("$help who", r"Help: \$who")
    joe.command("@destroy/instant Old Bell")

    yield "looks"
    ann.see("look", r"--=\[ Bar \]=--", "People: .*Joe")
    joe.command("&LABEL_PEOPLE here=Drinkers:")
    joe.command("&EXITS_AS here=compass")
    ann.see("look", "Drinkers: .*Joe", r"W  \*  E")
    joe.command("&LABEL_PEOPLE here=")
    joe.command("&EXITS_AS here=")

    yield "places"
    joe.see("$places", "no place to sit here")
    ann.see("$place/add chair=1", "not yours")
    joe.see("$place/add round table=2", "Place added: round table, with 2 seats")
    joe.see("$place/add bench=1", r"Place added: bench, with 1 seat\.")
    joe.see("$join 1", "You join round table")
    ann.see("$join joe", "You join round table")
    ann.see("$tt :smiles.", "At round table, Ann smiles")
    joe.see("@@", "At round table, Ann smiles")
    wizard.see("$places", "round table .*(Joe and Ann|Ann and Joe)", no=["smiles"])
    wizard.see("$join 1", "no free seat")
    joe.see("look", "Places to sit: .1. round table, .2. bench", "At round table: (Joe and Ann|Ann and Joe)", no=["At bench"])
    ann.see("$join bench", "You join bench")
    joe.see("look", "At round table: Joe\\s", "At bench: Ann")
    joe.see("$place/remove 1", "Place removed: round table")
    ann.see("$places", "2. bench .*Ann", no=["round table"])
    ann.see("$depart", "You leave bench")
    joe.see("look", "Places to sit: .2. bench", no=["At bench"])
    joe.see("$place/add the big desk=2", "Place added: the big desk")
    joe.command("think set(here,RESERVED_3:[num(me)])")
    joe.command("@set here/RESERVED_3=visual")
    ann.see("look", ".2. bench, .3. big desk")
    ann.see("$join desk", "You join the big desk")
    ann.see("$places", "1 free +.1 reserved. Ann")
    wizard.see("$join desk", "still free there is reserved")
    joe.see("$join desk", "You join the big desk")
    ann.see("$places", "0 free", no=["reserved"])
    wizard.see("$join desk", "no free seat")
    ann.command("$depart")
    wizard.see("$join desk", "You join the big desk")
    wizard.command("$depart")
    joe.command("$depart")
    joe.see("$place/remove 3", "Place removed: the big desk")
    joe.command("&RESERVED_3 here=")

    yield "views"
    joe.see("$view/set window=The [add(1,1)] streets", "View saved: window, for Bar")
    ann.see("$view win", "The 2 streets")
    ann.see("$view/set window=x", "not yours")
    joe.command("&VIEW_FLOOR here=[add(2,2)] tiles")
    joe.command("@set here/VIEW_FLOOR=visual")
    ann.see("$view", "floor, window")
    ann.see("$view floor", r"\[add\(2,2\)\] tiles")
    joe.command("@create Lamp")
    joe.command("drop Lamp")
    joe.see("$view/set lamp/bulb=Hot", "View saved: bulb, for Lamp")
    ann.see("$view lamp/bulb", "Hot")
    joe.see("$view/set win=", "removed")
    ann.see("$view", "Lamp: bulb", no=["window"])

    ann.see("look", "Places to sit: .2. bench", "Look closer: floor")

    yield "wardrobe"
    ann.see("$ds/save face=A round face.", "Piece saved: face")
    ann.see("$ds/save coat=A blue coat.", "Piece saved: coat")
    ann.see("$ds/wear face, coat", "You wear: face and coat", "type this line once")
    ann.command(f"@desc me=[u({number('wardrobe')}/LOOK,num(me))]")
    joe.see("look ann", r"A round face\. A blue coat\.")
    ann.see("$ds/off coat", "You wear: face", no=["type this line"])
    joe.see("look ann", r"A round face\.", no=["coat"])
    ann.see("$ds/wear hat", r'There is no piece "hat"\. To see them: \$ds')

    yield "voices"
    joe.see("$name Wizard", "name of another player")
    joe.see("$name Lord Chantris", "now hear: Lord Chantris")
    joe.command("say hello")
    ann.see("@@", 'Lord Chantris says,? "hello')
    ann.see("$name/who", r"Lord Chantris +Joe")
    joe.see("$name/off", "Joe again")
    joe.see("$mutter ann=I will <be there> at noon", "You mutter to Ann")
    ann.see("@@", 'mutters to Ann: "I will be there at noon"')
    wizard.see("@@", 'mutters to Ann: ".*be there', no=["{", "<"])
    joe.see("$mutter bob=x", "Nobody by that name")

    yield "ways and doors"
    joe.command("@open Door;north;n")
    cellar = wizard.value("create(Cellar,10,r)")
    wizard.command(f"@parent {cellar}={number('room_parent')}")
    wizard.command(f"@set {cellar}=NAVIGABLE")
    wizard.command(f"@chown {cellar}=*Joe")
    joe.command(f"@link door={cellar}")
    joe.command(f"@parent door={number('door_parent')}")
    joe.see("$compass", "Cellar|Door")
    joe.see(f"@open/location {cellar}=Door;south;s={room}", "")
    wizard.command(f"@tel me={cellar}")
    back = wizard.value(f"first(lexits({cellar}))")

    if not back.startswith("#-"):
        wizard.command(f"@parent {back}={number('door_parent')}")

    ann.see("$path cellar", "To go to Cellar: Door")
    joe.see("$path/add The Deep", "Name saved: the_deep, for Bar")
    wizard.see("$path nowhere at all", "do not know where")
    joe.see("$lock door", "You lock the door")
    ann.see("door", "The door is locked")
    ann.see("$unlock door", "do not have the key")
    ann.see("$knock door", "You knock")
    wizard.see("@@", "Somebody knocks")
    joe.see("$key/add door=ann", "Ann now opens this door")
    joe.see("$keys door", "keys of this door: Ann")
    ann.see("$unlock door", "You unlock the door")
    joe.see("$shout Hey", "You shout")
    ann.see("door", "You open the door", "Cellar")
    wizard.command(f"@tel *Ann={room}")

    yield "groups"
    joe.see("$group/create eagles=Pilots", "Only the staff")
    wizard.see("$group/create eagles=The Pilots", "Group created: eagles")
    ann.see("$group/join eag", "Ask one of its leaders: Wizard")
    wizard.see("$group/add eagles=joe", "Joe is now a member")
    wizard.see("$group/rank eagles/joe=Captain", "Joe in The Pilots: Captain")
    wizard.see("$group/open eagles", "Everybody can now join")
    ann.see("$group/join eag", "Ann joins The Pilots")
    ann.see("$group eagles", "Ann .*Member", "Joe .*Captain", "Wizard .*leader")
    ann.see("$group/remove eagles=joe", "do not lead")
    ann.see(f"think <[u({number('groups')}/IS_MEMBER,eagles,%#)][u({number('groups')}/IS_MEMBER,nothing,%#)]>", "<10>")
    ann.see("$group/leave eagles", "Ann leaves")
    wizard.see("$group/delete eagles", "Group deleted")
    ann.see("$groups", "no group yet")

    yield "zones"
    zones = number("zones")
    wizard.command(f"@tel me={room}")
    ann.see("$zones", "no zone yet")
    ann.see("$zone", "in no zone")
    ann.see("$zone/create Moon", "Only the staff")

    for name in ("The Moon", "Alpha", "Eagle One"):
        wizard.see(f"$zone/create {name}", f"Zone created: {name}")

    wizard.see("$zone/create alpha", "This zone exists")
    wizard.see("$zone/create a/b", "A name begins")
    wizard.see("$zone/create 1b", "A name begins")
    wizard.see("$zone/move alpha=moon", "Alpha is now inside The Moon")
    wizard.see("$zone oon", "no zone")
    wizard.see("$zone/move eagle=alpha", "Eagle One is now inside Alpha")
    wizard.see("$zone/move the moon=eagle", "cannot be inside itself")
    wizard.see("$zone/delete alpha", "There are zones inside")
    alpha = wizard.value(f"u({zones}/FIND,alpha)")
    wizard.see(f"@chzone {room}={alpha}", "Zone changed")
    ann.see("$zone eagle", "Inside: +Alpha, The Moon")
    ann.see("$zones", "  The Moon", "     Alpha .*you are here", "        Eagle One")
    ann.see("$zone", "Alpha", "Inside: +The Moon", "Led by: +nobody", "Zones: +Eagle One", "not a member")

    yield "zone members"
    ann.see("$ranks", "Alpha has no ranks yet", no=["rank/names"])
    ann.see("$rank/names here=A|B", "Only the staff")
    wizard.see("$roster/add alpha=joe", "Joe is now a member of Alpha: Member")
    wizard.see("$rank joe=1", "no ranks yet")
    wizard.see("$rank/names alpha=Only", "two ranks at least")
    wizard.see("$rank/names alpha=Visitor|Crew||crew|Section Chief|Commander", "Visitor, Crew, Section Chief, Commander")
    joe.see("$ranks", "0. Visitor", "3. Commander +manages", "You are: Visitor")
    joe.see("$ranks eagle", "They are those of Alpha", "You are: Visitor")
    joe.see("$roster/add alpha=ann", "You do not manage Alpha")
    wizard.see("$rank joe=9", "no such rank")
    wizard.see("$rank joe=*", "no such rank")
    wizard.see("$rank nobody=crew", "Who is that")
    wizard.see("$rank ann=crew", "Ann is not a member of Alpha")
    wizard.see("$rank alpha/joe=com", "Joe in Alpha: Commander")
    joe.see("@@", "gives you a rank in Alpha: Commander")
    joe.see("$rank joe=crew", "cannot give up")
    joe.see("$roster/remove alpha=me", "cannot give up")
    joe.see("$roster/add alpha=ann", "Ann is now a member of Alpha: Visitor")
    joe.see("$rank ann=section", "Ann in Alpha: Section Chief")
    ann.see("$rank ann=commander", "do not manage")
    joe.see("$rank/chiefs alpha=section", "Only the staff")
    wizard.see("$rank/chiefs alpha=section", "managed from the rank: Section Chief")
    ann.see("$rank ann=commander", "lower than yours")
    ann.see("$rank joe=crew", "do not have a higher rank than Joe")
    ann.see("$roster/remove alpha=joe", "do not have a higher rank than Joe")
    ann.see("$roster/add alpha=wizard", "Wizard is now a member")
    ann.see("$rank wizard=section", "lower than yours")
    ann.see("$rank wizard=crew", "Wizard in Alpha: Crew")
    ann.see("$roster/remove alpha=wizard", "no longer a member")
    ann.see("$zone", "Led by: +Joe", "Members: +2, 2 connected", "You are: +Section Chief")

    yield "zones inside zones"
    wizard.see("$rank/names eagle=Passenger|Crew|Pilot", "Passenger, Crew, Pilot")
    ann.see("$roster/add eagle=ann", "do not manage")
    joe.see("$roster/add eagle=ann", "Ann is now a member of Eagle One: Passenger")
    joe.see("$rank eagle/ann=pilot", "Ann in Eagle One: Pilot")
    joe.see("$roster/remove alpha=ann", "no longer a member of Alpha")
    joe.see("$roster", "Joe .*Commander .*connected", "Eagle One: Ann")
    joe.see("$rank ann", r"Ann: Eagle One \(Pilot\)")
    joe.see("$finger ann", r"Serves in: +Eagle One \(Pilot\)")

    # %#, then the rank, then the zone: Joe commands the ship from above, Ann serves in the base with the ship
    def code(player, wanted, *calls):
        player.see("think <" + "".join(f"[u({zones}/{call})]" for call in calls) + ">", f"<{wanted}>")

    code(joe, "0111", "IS_MEMBER,%#,eagle", "IS_MEMBER,%#,alpha", "AT_LEAST,%#,pilot,eagle", "AT_LEAST,%#,commander")
    code(ann, "1110", "IS_MEMBER,%#,eagle", "IS_MEMBER,%#,the moon", "AT_LEAST,%#,pilot,eagle", "AT_LEAST,%#,visitor,alpha")
    code(ann, "0002", "AT_LEAST,%#,nothing,eagle", "AT_LEAST,%#,pilot,nowhere", "IS_MEMBER,%#,nowhere", "RANK_OF,%#,eagle")
    wizard.see("$rank/names eagle=above", "ranks of the zone above")
    ann.see("$ranks eagle", "You are: Section Chief")
    ann.see("$roster/remove eagle=me", "no longer a member of Eagle One")
    wizard.see("$zone/move eagle=nowhere", "in no other zone")

    for name in ("eagle", "alpha", "the moon"):
        wizard.see(f"$zone/delete {name}", "Zone deleted")

    ann.see("$zone", "in no zone")
    ann.see("$zones", "no zone yet")

    yield "many zones"
    costs = []

    for count in range(50):
        wizard.command(f"$zone/create Zone {count:02}")

        if count:
            wizard.command(f"$zone/move zone {count:02}=zone {0 if count < 8 else count // 8:02}")

    wizard.see("$zone/create One more", "too many zones")
    wizard.command("$rank/names zone 00=A|B|C|D")
    crowd = wizard.value("iter(lnum(60),objid(create(Extra,10,t)))").split()
    members = "|".join(f"{who[1:].replace(':', '_')}^{turn % 4}" for turn, who in enumerate(crowd))
    first = wizard.value(f"edit(mid(objid(u({zones}/FIND,zone 00)),1,40),:,_)")
    wizard.command(f"&DM_{first} {zones}={members}")
    wizard.see("$roster/add zone 00=ann", "Ann is now a member")
    wizard.see("$rank zone 00/ann=d", "Ann in Zone 00: D")
    ann.see("$roster/add zone 49=joe", "Joe is now a member of Zone 49")

    # The server stops at 2500 functions in one command
    for call in (f"u({zones}/TREE)", f"u({zones}/SHOW,u({zones}/FIND,zone 00))", f"u({zones}/ROSTER,u({zones}/FIND,zone 00))",
                 f"u({zones}/LIST_RANKS,u({zones}/FIND,zone 49))", f"u({zones}/AT_LEAST,%#,c,zone 49)", f"u({zones}/GIVE,u({zones}/FIND,zone 49),,num(*Joe),1)"):
        costs.append(wizard.value(f"setq(0,{call})][fcount()"))

        if not costs[-1].isdecimal() or int(costs[-1]) > 2000:
            raise Failure(f"too many functions for {call}: {costs}")

    print(f"    functions used with 50 zones: {costs}")

    for command, wanted in (("$zones", "Zone 49 .*1 member"), ("$zone zone 00", "Members: +62, 2 connected"), ("$roster zone 00", "and 21 others"), ("$roster zone 00", "Zone 49: Joe"),
                            ("$ranks zone 49", "You are: +D"), ("$rank joe", r"Zone 49 \(B\)"), (f"think <[u({zones}/AT_LEAST,%#,c,zone 49)]>", "<1>")):
        ann.see(command, wanted, no=["LIMIT"])

    wizard.command(f"@trigger {zones}/TICK")
    ann.see("$roster zone 49", "Joe")
    wizard.command("@dolist " + " ".join(who.split(":")[0] for who in crowd) + "={@destroy/instant ##}")
    wizard.command(f"@trigger {zones}/TICK")
    ann.see("$zone zone 00", "Members: +2, 2 connected")
    wizard.command(f"@dolist [u({zones}/ALL)]={{@destroy/instant ##}}")
    wizard.command(f"@trigger {zones}/TICK")
    ann.see("$zones", "no zone yet")

    yield "friends and hours"
    ann.see("$watch bill", "Who is that")
    ann.see("$watch joe", "told when Joe comes")
    joe.command("@@")
    joe.sock.sendall(b"QUIT\r\n")
    ann.see("@@", "Joe is gone")
    joe = Player("127.0.0.1", port, "Joe", PASSWORD)
    ann.see("@@", "Joe is here")
    ann.see("$watch/off joe", "no longer watch Joe")
    ann.see("$online", "Nothing is known")
    wizard.command(f"@trigger {number('friends')}/TICK")
    ann.see("$online joe", r"=+ +100%", r"0%")
    ann.see("$online", r"=+ +[345]")
    joe.see("$online/hide", "no longer counted")
    ann.see("$online joe", "Nothing is known")

    yield "ambience"
    ann.see("$ambience/add x", "not yours")
    joe.see("$ambience/add Rain | wind; [add(1,1)] drops.", r"Event added: Rain . wind; 2 drops")
    joe.see("$ambience/every 1", "every 1 min")
    joe.see("$ambience", r"1\. Rain / wind; 2 drops\.")
    ann.see("$ambience/off", "silent for you")
    wizard.command(f"@trigger {number('ambience')}/TICK")
    joe.see("@@", "Rain / wind")
    ann.see("$ambience/on", "again", no=["Rain"])
    joe.see("$ambience/remove 1", "Event removed: Rain")

    yield "comments"
    ann.see("$comment The door | is stuck", "Thank you")
    ann.see("$comments", "not yours")
    joe.see("$comments/all", r"Bar +1 ")
    joe.see("$comments", "Ann, .*", "The door / is stuck")
    joe.see("$comments/clear", "Comments deleted: Bar")

    yield "passing rooms"
    owner = wizard.value(f"owner({number('rooms')})")
    model = wizard.value("create(Models,10)")
    wizard.command(f"@chown {model}={owner}")

    for name, value in (("RNAME_SIT", "$Color Room"), ("RDESC_SIT", "A $tool for the $type, $color."), ("P_COLOR", "red|blue"), ("P_TYPE", "guard|servant"),
                        ("P_TOOL", "sword|broom"), ("LINK_SIT", "type tool"), ("MODEL_ROOMS", "x")):
        wizard.command(f"&{name} {model}={value}")

    joe.see("$room", "no passing room here")
    hall = wizard.value("create(Hall,10,r)")
    wizard.command(f"&MODEL_ROOMS {hall}={model}")
    wizard.command(f"@chown {hall}={owner}")
    wizard.command(f"@tel *Ann={hall}")

    for _ in range(4):
        ann.see("$room/test", "Name: (Red|Blue) Room", "A (sword for the guard|broom for the servant), (red|blue)")

    name = re.search("way in: (Red|Blue) Room", ann.see("$room", "way in"))[1]
    passing = wizard.value(f"before(last(get({number('rooms')}/ROOMS)),:)")
    ann.see(name.lower(), f"{name} Room")
    wizard.command(f"@trigger {number('rooms')}/TICK")
    ann.see("look", f"{name} Room")
    ann.see("out", "Hall")
    wizard.command(f"@trigger {number('rooms')}/TICK")
    time.sleep(0.2)
    ann.see(f"think <[get({number('rooms')}/ROOMS)]>", "<>|PERMISSION")

    if wizard.value(f"t(match(room thing,type({passing})))") == "1":
        raise Failure("the passing room is still there")

    yield "hostile texts"
    # The player writes code that arrives as a text. If something evaluates it, 40+2 becomes 42
    code = "x%[pemit%(%%#,CODE%[add%(40,2%)%]%)%]%[add%(40,2%)%];@pemit %%#=CODE%[add%(40,2%)%]},{@pemit %%#=CODE%[add%(40,2%)%]"
    wizard.command(f"@tel *Ann={room}")

    for text in ("$help {}", "$who {}", "$where {}", "$finger {}", "$finger/set plan={}", "$finger/set {}=x", "$finger/clear {}", "$finger joe", "$last {}",
                 "$place/add {}=1", "$places", "$place {}", "$join {}", "$join 2", "$tt {}", "$depart", "$place/remove {}", "$view/set hole={}", "$view/set {}=x",
                 "$view", "$view hole", "$view {}", "$view/set hole=", "$ds/save hat={}", "$ds/save {}=x", "$ds/wear {}", "$ds/wear hat", "$ds", "$ds/show hat", "$ds/show {}",
                 "$ds/add {}", "$ds/off {}", "$ds/delete {}", "$name {}", "$name", "$name/who", "$name {{{}", "say {}", "$name/off", "$mutter ann={}", "$mutter ann=<{}>", "$mutter ann=:{}", "$mutter {}=x",
                 "$shout {}", "$path {}", "$path/add {}", "$path", "$path/remove {}", "$lock {}", "$unlock {}", "$knock {}", "$keys {}", "$key/add door={}",
                 "$key/add {}=x", "$key/remove door={}", "$zone {}", "$zone/create {}", "$zone/move {}={}", "$zone/delete {}", "$roster {}", "$roster/add {}={}", "$roster/remove {}={}", "$ranks {}", "$rank {}", "$rank {}=1", "$rank me={}", "$rank/names {}={}", "$rank/chiefs {}={}", "$group {}", "$gwho {}", "$group/join {}", "$group/create {}=x", "$group/add {}=x", "$watch {}",
                 "$watch/off {}", "$online {}", "$ambience/add {}", "$ambience", "$ambience/every {}", "$ambience/remove {}", "$ambience/remove 1", "$comment {}",
                 "$comments", "$comments/clear", "$ooc {}", "$ooc :{}", "$ooc/mark {}", "$ooc/zone {}", "$rp/on {}", "$rp", "$meet {}", "$meet/go {}", "$meet/bring {}",
                 "$meet/no {}", "$staff/add {}=x", "$staff/remove {}", "$rp/off", "$scene {}", "$scene", "$turns", "$calendar {}", "$calendar/zone {}", "$calendar/add {}=x", "$calendar/add 2027-12-01 10:00={}/{}",
                 "$calendar/join {}", "$calendar/leave {}", "$calendar/remove {}", "$calendar", "$calendar 1", "$request {}", "$requests", "$requests {}", "$requests 1", "$request/answer {}={}",
                 "$request/answer 1={}", "$request/take {}", "$request/close {}", "look me", "look", "$scene/end"):
        for player in (joe,):
            player.command(text.replace("{}", code))

    for text in ("$zone/create Host", "$rank/names host={}|b|c", "$ranks host", "$roster/add host=joe", "$rank host/joe=1", "$rank joe", "$finger joe",
                 "$zone host", "$zones", "$roster host", "$rank/chiefs host={}", "$zone/move {}={}", "$rank/names {}={}", "$zone/create {}", "$zone/delete {}", "$zone/delete host",
                 "$staff/add joe={}", "$staff/add {}={}", "$staff", "$staff/all", "$staff/remove joe", "$staff/remove {}", "$ooc/mark {}", "$ooc/zone {}", "$requests", "$requests 1", "$request/answer 1={}", "$request/close 1", "$calendar", "$calendar 1", "$calendar/remove 1"):
        wizard.command(text.replace("{}", code))

    time.sleep(0.5)
    wizard.command(f"@trigger {number('ambience')}/TICK")
    time.sleep(0.2)

    for player in (joe, ann, wizard):
        seen = "\n".join(player.command("@@") + player.history)
        found = re.search(r".*(CODE42|x42).*", seen)

        if found:
            raise Failure(f"a text was evaluated: {found[0]}")

    if not any("CODE[add(40,2)]" in line for line in ann.history):
        raise Failure("the hostile texts did not arrive")

    yield "in and out of character"
    lounge, street, attic = (wizard.value(f"create({name},10,r)") for name in ("Lounge", "Street", "Attic"))

    def where(player, place):
        """The player arrives in this place."""
        end = time.monotonic() + 3

        while wizard.value(f"loc(*{player})") != place:
            if time.monotonic() > end:
                raise Failure(f"{player} is in {wizard.value(f'name(loc(*{player}))')}, and not in {wizard.value(f'name({place})')}")

            time.sleep(0.03)

    for name in ("Joe", "Ann", "me"):
        wizard.command(f"@tel {name if name == 'me' else '*' + name}={street}")

    joe.see("$ooc", "in character", r"\$ooc/go")
    joe.see("$ooc hello %[add(1,1)%], %%n; you", r'<OOC> Joe says,? "hello \[add\(1,1\)\], %n; you"')
    ann.see("@@", r'<OOC> Joe says,? "hello \[add\(1,1\)\], %n; you"')
    joe.see("$ooc :waves", "<OOC> Joe waves")
    joe.see("$ooc ;'s hat", "<OOC> Joe's hat")
    joe.see("$ooc |The Wizard waves", r'<OOC> Joe says,? "\|The Wizard waves"')
    wizard.command("@set here=AUDITORIUM")
    wizard.command("@lock/speech here=me")
    wizard.command("@aenter here=@emit SOMEBODY CAME")
    wizard.command("@oenter here=SOMEBODY CAME")
    wizard.command("@lock/telout here=me")
    joe.see("$ooc psst", "may not speak", no=["<OOC>"])
    joe.see("$ooc psst", "may not speak", no=["<OOC>"])
    time.sleep(0.2)

    if any("SOMEBODY CAME" in line or "Mover" in line for line in ann.command("@@") + ann.history):
        raise Failure("the mover was seen")

    if wizard.value(f"loc({number('mover')})") != number("storage"):
        raise Failure("the mover did not come back")

    for name in ("aenter", "oenter", "unlock/telout"):
        wizard.command(f"@{name} here=" if name != "unlock/telout" else "@unlock/telout here")

    wizard.command("@unlock/speech here")
    joe.see("$ooc psst", "<OOC> Joe says")
    wizard.command("@set *Joe=GAGGED")
    ann.see("@@")
    joe.command("$ooc gagged")
    time.sleep(0.2)
    ann.see("@@", no=["gagged"])
    wizard.command("@set *Joe=!GAGGED")

    joe.see("$ooc/go", "Nobody has chosen")
    joe.see("$ooc/lounge", "Only the staff")
    joe.see("$ooc/mark ooc", "not yours")
    joe.see("$ooc/zone ooc", "in no zone")
    ann.see("$where", "Street", no=[r"\(ooc\)"])
    wizard.command(f"@tel me={lounge}")
    wizard.see("$ooc/lounge", "now leads here")
    wizard.command(f"@tel me={street}")
    joe.see("$ic", "in character already")
    joe.see("$ooc/go", "You are out of character")
    where("Joe", lounge)
    joe.see("$ooc/go", "out of character already")
    joe.see("$ooc", "out of character", r"\$ic")
    ann.see("$where", r"Lounge \(ooc\) +Joe", "Street +")
    joe.see("$ic", "You are in character")
    where("Joe", street)

    # It is a return, and not a key: the place is forgotten once they are back
    wizard.command(f"@tel *Joe={lounge}")
    joe.see("$ic", "Nobody has chosen")
    wizard.command(f"@tel *Joe={street}")
    wizard.command(f"@power {number('mover')}=!tel_anything")
    joe.see("$ooc/go", "must give its power")
    wizard.command(f"@power {number('mover')}=tel_anything")

    # The place where they played is closed, gone, or not known
    joe.see("$ooc/go", "You are out of character")
    wizard.command(f"@lock/tport {street}=me")
    joe.see("$ic", "closed to you")
    wizard.command(f"@unlock/tport {street}")
    wizard.command("@set *Joe=FIXED")
    joe.see("$ic", "You cannot be moved")
    wizard.command("@set *Joe=!FIXED")
    where("Joe", lounge)
    wizard.command(f"@tel *Ann={attic}")
    ann.see("$ooc/go", "You are out of character")
    wizard.command(f"@destroy/override/instant {attic}")
    ann.see("$ic", "Nobody has chosen")
    wizard.see("$ic/start", "now leads here")
    ann.see("$ic", "You are in character")
    where("Ann", street)
    wizard.command(f"@lock/telout {street}=me")
    ann.see("$ooc/go", "Something holds you back")
    wizard.command(f"@unlock/telout {street}")

    # The mark of the zone, and the one of a room in it
    ship = wizard.value("create(Ship,10,r)")
    wizard.see("$zone/create Halls", "Halls")
    halls = wizard.value(f"u({number('zones')}/FIND,halls)")
    wizard.command(f"@parent {ship}={number('room_parent')}")
    wizard.command(f"@chzone {ship}={halls}")
    wizard.command(f"@tel me={ship}")
    wizard.see("$ooc/zone ooc", "Halls are now out of character")
    wizard.see("$ooc", "out of character")
    wizard.see("$ooc/mark ic", "in character")
    wizard.see("$ooc", "is in character")
    wizard.see("$ooc/mark none", "out of character")
    wizard.see("$ooc/mark both", "Which one")
    wizard.see("$ooc/zone none", "in character")
    wizard.command(f"@chown {ship}=*Joe")
    wizard.command(f"@tel *Joe={ship}")
    joe.see("$ooc/mark ooc", "out of character")
    joe.see("$ooc/zone ooc", "Only the staff")

    # Nobody can use the mover by themselves, nor read what moves the players
    joe.command(f"think [u({number('mover')}/CARRY,*Ann,{ship})]")
    joe.see(f"think <[get({number('mover')}/CARRY)]>", no=["tel"])
    where("Ann", street)

    yield "scenes"
    joe.see("$rp", "Nobody at this time")
    joe.see("$rp/on A walk %[add(1,1)%], in the rain; slowly", "in the list")
    ann.see("$rp", "Joe", r"Ship \(ooc\)", r"A walk \[add\(1,1\)\], in the rain; slowly")
    ann.see("$where", r"Joe \(rp\)")
    joe.see("$rp/off", "no longer")
    ann.see("$rp/on", "in the list")
    joe.see("$rp", "Ann", no=["Joe"])
    ann.see("$meet nobody", "Who is that")
    ann.see("$meet ann", "yourself")
    joe.see("$meet/go ann", "does not ask")
    ann.see("$meet joe", "You ask Joe")
    ann.see("$meet joe", "already")
    joe.see("$meet", "Ann", r"\$meet/go")
    joe.see("$meet/bring ann", "Ann joins you")
    where("Ann", ship)
    joe.see("$meet/bring ann", "does not ask")
    ann.see("$ooc/mark ic", "not yours")
    wizard.command(f"@tel *Ann={street}")
    ann.see("$meet joe", "You ask Joe")
    joe.see("$meet/go ann", "You join Ann")
    where("Joe", street)
    joe.see("$meet wizard", "You ask Wizard")
    wizard.see("$meet/no joe", "You let Joe know")
    joe.see("@@", "cannot meet you now")
    joe.see("$meet/off", "Nobody can ask")
    ann.see("$meet joe", "does not want")
    joe.see("$meet/on", "can ask")

    # The answer comes too late, the player is FIXED, the room is closed, or the place is not told
    wizard.command(f"@tel *Ann={ship}")
    ann.see("$meet joe", "You ask Joe")
    wizard.command(f"&PATIENCE {number('scenes')}=0")
    joe.see("$meet/go ann", "waited too long")
    wizard.command(f"&PATIENCE {number('scenes')}=600")
    joe.see("$meet/no ann", "You let Ann know")
    ann.see("$meet joe", "You ask Joe")
    wizard.command("@set *Ann=FIXED")
    joe.see("$meet/bring ann", "Ann cannot be moved")
    wizard.command("@set *Ann=!FIXED")
    where("Ann", ship)
    ann.see("$meet joe", "You ask Joe")
    wizard.command(f"@lock/tport {ship}=me")
    joe.see("$meet/go ann", "closed to you")
    wizard.command(f"@unlock/tport {ship}")
    ann.command("@set me=UNFINDABLE")
    ann.see("$meet joe", "You ask Joe")
    joe.see("$meet/go ann", "does not let you know")
    ann.see("$meet joe", "You ask Joe")
    joe.see("$meet/bring ann", "Ann joins you")
    where("Ann", street)
    ann.command("@set me=!UNFINDABLE")
    other = Player("127.0.0.1", port, "Ann", PASSWORD)
    other.sock.close()
    time.sleep(0.5)
    joe.see("$rp", "Ann")

    yield "staff"
    joe.see("$staff", "Nobody of the staff")
    joe.see("$staff/add joe=Everything", "Only the staff can do this")
    wizard.see("$staff/add joe=Helps the builders; %[add(1,1)%]", r"Staff member saved: Joe, Helps the builders; \[add\(1,1\)\]")
    ann.see("$staff", "Joe +idle", r"Helps the builders; 2|Helps the builders; \[add")
    joe.see("$staff/off", "off duty")
    ann.see("$staff", "Nobody of the staff", no=["Joe"])
    ann.see("$staff/all", "Joe +off duty")
    joe.see("$staff/on", "on duty")
    ann.see("$staff/off", "not in the list")
    wizard.see("$staff/remove joe", "Staff member removed: Joe")
    ann.see("$staff/all", "Nobody is in this list")

    yield "the scene of a place"
    scene = number("scene")

    for who in ("Joe", "Ann"):
        wizard.command(f"@tel *{who}={room}")

    wizard.command(f"@tel me={street}")
    joe.see("$scene", "Nobody has set the scene", r"\$scene <text>")
    joe.see("$turns", "Nobody has spoken here|Last words")
    ann.see("$scene Rain | and wind; %[add(1,1)%], everywhere", "Scene saved: Bar")
    joe.see("@@", "Ann sets the scene: Rain")
    joe.see("look", r"(?m)^Scene: Rain / and wind; \[add\(1,1\)\], everywhere$")
    joe.see("$scene", "Rain / and wind", "By: +Ann, ")
    ann.command("say first")
    joe.see("$turns", r"1\. Ann +\d+s ago", "Joe +not yet")
    joe.command("pose second")
    time.sleep(0.2)
    ann.see("$turns", r"(?s)1\. Ann.*2\. Joe")
    ann.command("pose answers")
    time.sleep(0.2)
    ann.see("$turns", r"(?s)1\. Joe.*2\. Ann", no=["not yet"])
    # Who wrote it is here: Joe owns the room, and can change it. Ann cannot change the scene of Joe
    joe.see("$scene Dust", "Scene saved")
    joe.see("$turns", "Nobody has spoken here")
    ann.see("$scene Mine", "Joe has set the scene, and is still here")
    ann.see("$scene/end", "Joe has set the scene, and is still here")
    wizard.command(f"@tel *Joe={street}")
    ann.see("$scene Mine now", "Scene saved")
    ann.see("$scene/end", "Scene ended: Bar")
    ann.see("$scene/end", "Nobody has set")
    ann.see("look", "Exits|People", no=["Scene:"])
    ann.see(f"$scene {'long ' * 250}", "too long: 1000")
    # It stays as long as somebody is there
    ann.see("$scene A candle", "Scene saved")
    wizard.command(f"@trigger {scene}/TICK")
    ann.see("$scene", "A candle")
    wizard.command(f"@tel *Ann={street}")
    wizard.command(f"@trigger {scene}/TICK")
    time.sleep(0.2)
    wizard.command(f"@tel *Ann={room}")
    ann.see("$scene", "Nobody has set the scene")
    ann.see("$turns", "Nobody has spoken")
    # A room that does not use SPEECHMOD
    plain = wizard.value("create(Plain,10,r)")
    wizard.command(f"@tel *Ann={plain}")
    ann.command("say nobody counts")
    ann.see("$turns", "does not count the turns", "SPEECHMOD")
    wizard.command(f"@tel *Ann={street}")

    yield "calendar"
    calendar = number("calendar")

    for letter in "EWN":
        wizard.command(f"@wipe {calendar}/{letter}_*")

    wizard.command(f"&COUNTER {calendar}=")
    joe.see("$calendar", "Nothing is planned", r"\$calendar/add", "Hours: ")
    joe.see("$calendar/zone Nowhere/Bad", "no such zone")
    joe.see("$calendar/zone utc", "hours of utc")
    ann.see("$calendar/zone 5", "hours of 5")
    at = time.gmtime(time.time() + 3 * 86400)
    day, hour = time.strftime("%Y-%m-%d", at), "12:30"
    joe.see(f"$calendar/add {day} {hour}=A walk; %[add(1,1)%]/Bring a suit, or two | x", r"Event added: A walk; \[add\(1,1\)\], \w+ \d+ \w+ 12:30")
    joe.see("$calendar", r"\*   1\. \w+ \d+ \w+ 12:30 +A walk; \[add\(1,1\)\] +1")
    ann.see("$calendar", r"    1\. \w+ \d+ \w+ 17:30 +A walk")
    ann.see("$calendar 1", "A walk", "17:30", "By: +Joe", "Players: +Joe", r"Bring a suit, or two \| x", r"\$calendar/join 1")
    ann.see("$calendar/join 1", "You come to: A walk")
    ann.see("$calendar/join 1", "already")
    ann.see("$calendar 1", r"Ann(,| and) Joe|Joe(,| and) Ann", r"\$calendar/leave 1")
    ann.see("$calendar/leave 1", "no longer come")
    ann.see("$calendar/leave 1", "not in the list")
    ann.see("$calendar/join 1", "You come to")
    ann.see("$calendar/remove 1", "not yours")
    ann.see("$calendar 7", 'no event "7"')
    ann.see("$calendar/join x", 'no event "x"')

    for bad, answer in (("tomorrow", "do not understand"), ("2027-02-31 10:00", "do not understand"), ("2030-13-01 10:00", "do not understand"), (f"{day} 25:00", "do not understand"),
                        ("2020-01-01 10:00", "in the past"), ("2100-01-01 10:00", "more than one year")):
        ann.see(f"$calendar/add {bad}=x", answer)

    # The same hour is another moment in another zone
    ann.see(f"$calendar/add {day} 17:30=Same hour", "17:30")
    joe.see("$calendar 2", "12:30")

    for turn in range(4):
        ann.command(f"$calendar/add {day} 18:0{turn}=More")

    ann.see(f"$calendar/add {day} 19:00=Too many", "5 events already")
    # Somebody comes back: the words before the beginning, at the beginning, and the end
    first, rest = wizard.value(f"get({calendar}/E_1)").split("^", 1)
    rest = rest.split("^", 1)[1]
    wizard.command(f"&E_1 {calendar}={first}^[add(secs(),600)]^{rest.split('^')[0].split(';')[0]}^x".replace("[add(secs(),600)]", str(int(time.time()) + 600)))
    wizard.command(f"@trigger {calendar}/TICK")
    ann.see("@@", r'Calendar: "A walk" begins in')
    wizard.command(f"@trigger {calendar}/TICK")
    ann.see("$calendar 1", "A walk", no=["begins in"])
    wizard.command(f"&E_1 {calendar}={first}^{int(time.time()) - 5}^A walk^x")
    wizard.command(f"@trigger {calendar}/TICK")
    ann.see("@@", r'Calendar: "A walk" begins now')
    ann.see("$calendar 1", "it has begun")
    wizard.command(f"&E_1 {calendar}={first}^{int(time.time()) - 20000}^A walk^x")
    wizard.command(f"@trigger {calendar}/TICK")
    time.sleep(0.2)
    ann.see("$calendar 1", "no event", no=["begins"])
    joe.see("$calendar/join 2", "You come to")
    ann.see("$calendar/remove 2", "Event removed: Same hour")
    joe.see("@@", '"Same hour" will not happen')
    wizard.see("$calendar/remove 3", "Event removed")

    # A full calendar stays under the limit of the functions
    for turn in range(40):
        wizard.command(f"&E_9{turn:02} {calendar}={first}^{int(time.time()) + 90000 + turn}^Event {turn}^x")

    ann.see(f"$calendar/add {day} 19:00=Full", "5 events already|is full")
    cost = wizard.value(f"setq(0,u({calendar}/LIST))][fcount()")

    if not cost.isdecimal() or int(cost) > 2000:
        raise Failure(f"too many functions for a full calendar: {cost}")

    print(f"    functions used by a full calendar: {cost}")
    wizard.command(f"@wipe {calendar}/E_9*")
    ann.command("$calendar/zone none")

    yield "requests"
    requests = number("requests")

    for letter in ("R", "RC", "A", "H", "U", "Z"):
        wizard.command(f"@wipe {requests}/{letter}_*")

    wizard.command(f"&COUNTER {requests}=")
    joe.see("$requests", "You have asked for nothing", r"\$request <text>")
    joe.see("$request A new name; %[add(1,1)%], please | now", r"Request sent: 1\.", "Nobody of the staff is on duty")
    joe.see("$requests", r"1\. Joe +\d+s +new +A new name; \[add\(1,1\)\]")
    # Nobody else can read it, nor learn that it exists
    ann.see("$requests", "You have asked for nothing", no=["new name"])

    for command in ("$requests 1", "$request/answer 1=x", "$request/close 1"):
        ann.see(command, 'no request "1"', no=["new name"])

    ann.see("$request/take 1", "Only the staff can do this")
    ann.see(f"think <[get({requests}/R_1)][u({requests}/TEXT,R_1)][u({requests}/SHOW,1)]>", "<", no=["new name"])
    wizard.see("$staff/add ann=Helps", "Staff member saved")
    ann.see("$requests", r"1\. Joe")
    ann.see("$requests 1", "Request 1: new", r"A new name; \[add\(1,1\)\], please \| now")
    ann.see("$request/take 1", "Request taken: 1")
    joe.see("@@", "Request 1: Ann takes care of it")
    ann.see("$request/answer 1=Which one; %[add(1,1)%], exactly?", "Answer sent")
    joe.see("@@", "Request 1: Ann answers", r"\$requests 1")
    joe.see("$requests", r"\*   1\. Joe +\d+s +Ann ")
    joe.see("$requests 1", "Request 1: Ann is in charge", r"Which one; \[add\(1,1\)\], exactly\?")
    joe.see("$requests", r"(?m)^    1\. Joe")
    joe.see("$request/answer 1=Lord Joe", "Answer sent")
    ann.see("@@", "Request 1: Joe answers")
    joe.see("$request Another thing", r"Request sent: 2\.", no=["Nobody of the staff"])
    ann.see("@@", "Request 2: Joe asks for something")
    ann.see("$request/close 1", "Request closed: 1")
    joe.see("@@", "Request 1: Ann closes it")
    ann.see("$requests", r"2\. Joe", no=[r"1\. Joe"])
    joe.see("$requests", r"1\. Joe +\d+s +closed", r"2\. Joe +\d+s +new")
    joe.see("$request/answer 1=More", "This request is closed")
    joe.see("$requests 99", 'no request "99"')
    # Joe has not read that it was closed: they learn it when they come back
    joe.sock.close()
    time.sleep(0.5)
    joe = Player("127.0.0.1", port, "Joe", PASSWORD)
    time.sleep(0.3)
    joe.command("@@")

    if not any("Your requests: there is something new" in line for line in joe.history):
        raise Failure(f"no word about the closed request: {joe.history}")

    joe.see("$requests 1", "Request 1: closed", "Lord Joe")

    for turn in range(4):
        joe.command(f"$request Number {turn}")

    joe.see("$request One more", "5 open requests already")
    joe.see(f"$request {'long ' * 400}", "too long: 1500")
    wizard.see("$staff/remove ann", "removed")
    ann.see("$requests 2", "no request")
    # Two weeks later
    wizard.command(f"@trigger {requests}/TICK")
    joe.see("$requests 1", "closed")
    wizard.command(f"&Z_1 {requests}={int(time.time()) - 15 * 86400}")
    wizard.command(f"@trigger {requests}/TICK")
    time.sleep(0.2)
    joe.see("$requests 1", "no request")

    if wizard.value(f"lattr({requests}/?_1)"):
        raise Failure(f"something remains of an old request: {wizard.value(f'lattr({requests}/?_1)')}")

    for turn in range(28):
        wizard.command(f"&R_9{turn:02} {requests}={first}^{int(time.time()) - turn}^Request {turn}")

    wizard.see("$request No space", "too many requests")
    cost = wizard.value(f"setq(0,u({requests}/LIST_ALL))][fcount()")

    if not cost.isdecimal() or int(cost) > 2000:
        raise Failure(f"too many functions for all the requests: {cost}")

    print(f"    functions used by a full list of requests: {cost}")
    wizard.command(f"@wipe {requests}/R_*")

    yield "the same look"
    wizard.command(f"@tel me={street}")
    wizard.command("$place/add corner=2")
    wizard.command("$view/set clock=An old clock")
    wizard.command("$ambience/add The wind blows.")
    wizard.command("$ds/save hat=A red hat")
    wizard.command("$ds/wear hat")
    wizard.command("$watch ann")
    wizard.command("$rp/on A walk")
    wizard.command("$group/create lookers=Those who look")
    wizard.command("$staff/add ann=Looks at the screens")
    wizard.command("$name The Watcher")
    joe.command(f"@tel me={street}")
    wizard.command(f"@tel *Joe={street}")
    joe.command("$comment The same everywhere")
    joe.command("$scene A long text that must be cut in several lines, because it is more than what one line of the screen can show.")
    joe.command("say Hello")
    wizard.command(f"&E_901 {calendar}={first}^{int(time.time()) + 90000}^An event with a title that takes 40 places^{'A long text. ' * 12}")
    wizard.command(f"&R_901 {requests}={first}^{int(time.time()) - 90000}^{'A long text. ' * 12}")
    lists = ("$who", "$who zzz", "$where", "$finger", "$places", "$view", "$ds", "$name/who", "$compass", "$path", "$groups", "$group lookers", "$zones", "$zone halls",
             "$roster halls", "$watch", "$online", "$ambience", "$comments", "$comments/all", "$rp", "$meet", "$staff", "$staff/all", "$scene", "$turns", "$calendar", "$calendar 901", "$requests", "$requests 901", "$requests/mine",
             "$help", "$help here", "$help $group")

    for player in (wizard, joe):
        player.command("@@")

        for command in lists:
            lines = player.see(command, r"(?m)^-{78}$|not yours").split("\n")

            if "not yours" in lines[-1] or any("not yours" in line for line in lines):
                continue

            first = next((number for number, line in enumerate(lines) if line.startswith("--=[ ")), None)

            if first is None:
                raise Failure(f"{command}: no title in {lines}")

            last = lines.index("-" * 78)

            for count, line in enumerate(lines[first:]):
                if len(line.rstrip()) > 78:
                    raise Failure(f"{command}: this line is too long: {line!r}")

                if 0 < count < last - first and line.strip() and not line.startswith(("  ", "* ")) and "help" not in command:
                    raise Failure(f"{command}: this line has no margin: {line!r}")

            if len(lines[first]) != 78 or last == first + 1:
                raise Failure(f"{command}: this frame is not like the others: {lines}")

    # A command of the lists that needs more, typed alone, tells how to use it
    for label in joe.value(f"iter(get({number('core')}/SYSTEMS),iter(lattr(%i0/HELP_*),u({code}/LABEL,get(%i1/%i0),%i0),%b,|),%b,|)").split("|"):
        if label.startswith("$") and " " not in label:
            joe.command("@@")
            joe.see(label, r"\S", no=["Huh"])

    joe.see("$last", "needs more: .*\\$last <player>", r"\$help \$last")

    yield "the clocks"
    objects = build.read_sources()
    systems = wizard.value(f"get({number('core')}/SYSTEMS)").split()

    for when in ("at the beginning", "after a restart"):
        for one in systems:
            entries = "\n".join(wizard.command(f"@crontab {one}"))

            for name, wanted in (("CLEAN_WEEK", "17 5 * * 0"), ("TICK", wizard.value(f"xget({one},EVERY)"))):
                if wizard.value(f"hasattrp({one},{name})") == "1" and entries.count(f"/{name}: {wanted}\n") != 1:
                    raise Failure(f"{when}, {name} of {wizard.value(f'name({one})')} does not run once: {entries}")

        if when == "at the beginning":
            # What @admin has set is lost by a restart
            master = wizard.value("config(master_room)")
            wizard.command("@restart")
            time.sleep(1.5)
            wizard.command(f"@admin master_room={master.strip('#')}")

    yield "data of destroyed players"
    ann.see("$finger/set plan=Leave", "Field saved: Plan")
    who = number("who")
    before = wizard.value(f"words(lattr({who}/DP_*))")
    wizard.command("@destroy/override/instant *Ann")
    wizard.command(f"@trigger {who}/CLEAN_WEEK")
    time.sleep(0.3)

    if int(wizard.value(f"words(lattr({who}/DP_*))")) != int(before) - 1:
        raise Failure("the data of a destroyed player are still there")

    # The cleaning does not take the code for data
    for one in systems:
        wizard.command(f"@trigger {one}/CLEAN_WEEK")

    time.sleep(0.5)

    for one in systems:
        code = objects[wizard.value(f"get({one}/{build.KEY})")].attributes
        lost = [name for name in wizard.value(f"trim(squish(iter(get({one}/{build.NAMES}),ifelse(hasattr({one},%i0),,%i0))))").split() if code[name][0]]

        if lost:
            raise Failure(f"the cleaning of {wizard.value(f'name({one})')} removed {lost}")


def play(wizard, port, number, label):
    """Run the scenes. Returns the number of those that failed."""
    name = "start"

    try:
        for name in scenes(wizard, port, number):
            print(f"  {label}: {name}")
    except Failure as error:
        print(f"FAIL {label}, {name}: {error}")
        return 1

    return 0


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("game", type=pathlib.Path)
    parser.add_argument("--port", type=int, default=21600)
    args = parser.parse_args()

    if sys.platform == "linux" and not os.environ.get("MUDCORE_ISOLATED") and shutil.which("unshare"):
        command = 'ip link set lo up && exec "$0" "$@"'
        os.execvpe("unshare", ["unshare", "-rn", "sh", "-c", command, sys.executable, *sys.argv], {**os.environ, "MUDCORE_ISOLATED": "1"})

    objects = build.read_sources()
    wrong = build.check(objects)

    if wrong:
        sys.exit("\n".join(wrong))

    text, numbers = build.flatfile(objects)
    failed = 0

    with tempfile.TemporaryDirectory(prefix="mudcore-") as name:
        folder = pathlib.Path(name)

        # A new game
        (folder / "one").mkdir()
        (folder / "one/mudcore.flat").write_text(text)
        settings = (f"master_room {numbers['master']}\nplayer_starting_room {numbers['welcome']}\n"
                    f"player_starting_home {numbers['reception']}\ndefault_home {numbers['reception']}")
        server, wizard = start(args.game.resolve(), args.port, folder / "one", folder / "one/mudcore.flat", settings)

        try:
            failed += play(wizard, args.port, lambda key: f"#{numbers[key]}", "new game")
        finally:
            server.terminate()
            server.wait(20)

        # A game that exists: installed twice, then used
        (folder / "two").mkdir()
        server, wizard = start(args.game.resolve(), args.port + 20, folder / "two", settings="player_starting_room 0")

        try:
            wizard.see("@admin master_room=[create(Master,10,r)]", "Set")
            wizard.see(f"@pcreate Builder={PASSWORD}", "created")

            for power in ("free_money", "free_quota", "builder"):
                wizard.command(f"@power *Builder={power}")

            for turn in range(3):
                builder = Player("127.0.0.1", args.port + 20, "Builder", PASSWORD)
                todo = build.install(builder, objects, say=lambda text: None)

                if bool(todo) != (turn == 0):
                    raise Failure(f"installation {turn + 1}: the wizard has to type {todo}")

                # Its children have the attributes of a parent, and are not this parent
                parent = build.find(builder, "room_parent")
                builder.command(f"@parent [create(Child,10,r)]={parent[0]}")

                for command in todo:
                    wizard.command(command)

                # An update keeps the data of the players
                if turn == 1:
                    wizard.see("$group/create eagles=Kept", "Group created")
                    # In MudCore 2.2, the zones were the ranks
                    old = build.find(wizard, "zones")
                    wizard.command(f"&{build.KEY} {old[0]}=ranks")
                elif turn == 2:
                    wizard.see("$groups", "Kept")

                    if build.find(wizard, "zones") != old:
                        raise Failure("the object of the ranks did not become the one of the zones")

                    wizard.see("$group/delete eagles", "Group deleted")

            found = {key: " ".join(build.find(wizard, key)) for key in objects}
            failed += play(wizard, args.port + 20, found.get, "installed")
        except Failure as error:
            print(f"FAIL {error}")
            failed += 1
        finally:
            server.terminate()
            server.wait(20)

        for log in folder.glob("*/log"):
            if re.search("AddressSanitizer|runtime error", log.read_text(errors="replace")):
                print(f"FAIL memory error in {log.parent.name}:\n{log.read_text(errors='replace')[-3000:]}")
                failed += 1

    print("Passed" if not failed else f"{failed} failed")
    sys.exit(bool(failed))


if __name__ == "__main__":
    main()

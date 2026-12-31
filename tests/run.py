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
    joe.see("$help", "Wardrobe", "Doors", r"where, finger")
    joe.see("$help who", r"\+who\n", "connected")
    joe.see("$help mudcore", "Lydia Leong")
    joe.see("$help nothing at all", "no page")
    joe.see("$help place", "Several pages")

    yield "people"
    joe.see("+who", "Joe", "Ann", r"\d players connected")
    joe.see("+who a", "Ann", no=[r"\nJoe"])
    joe.see("+finger/set plan=I look, for; [add(1,1)] crews", r"Plan: I look, for; 2 crews")
    ann.see("+finger joe", "Connected for", "2 crews")
    joe.see("+finger/set secret=x", "There is no")
    joe.see("+finger/clear plan", "Plan: nothing")
    ann.see("+finger joe", "Connected for", no=["crews"])
    ann.see("+last wizard", "Wizard: Connected")
    ann.see("+where joe", "Joe is in")
    wizard.command(f"@tel *Joe={room}")
    joe.see("@set me=UNFINDABLE", "Set")
    ann.see("+where joe", "does not say where")
    joe.see("@set me=!UNFINDABLE", "Cleared")

    for player in (joe, ann, wizard):
        wizard.command(f"@tel {player.value('num(me)')}={room}")

    joe.command("look")

    yield "help of a place"
    joe.command("&HELP_TAP here=tap|open the tap")
    ann.see("$help here", "No special command")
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
    ann.see("$help", r"In every bar +song", r"Doors +knock")

    yield "looks"
    ann.see("look", r"--=\[ Bar \]=--", "People: .*Joe")
    joe.command("&LABEL_PEOPLE here=Drinkers:")
    joe.command("&EXITS_AS here=compass")
    ann.see("look", "Drinkers: .*Joe", r"W  \*  E")
    joe.command("&LABEL_PEOPLE here=")
    joe.command("&EXITS_AS here=")

    yield "places"
    joe.see("+places", "no special place")
    ann.see("+place/add chair=1", "not yours")
    joe.see("+place/add round table=2", "Added: round table, with 2 seats")
    joe.see("+place/add bench=1", "Added")
    joe.see("+join 1", "You join round table")
    ann.see("+join joe", "You join round table")
    ann.see("+tt :smiles.", "At round table, Ann smiles")
    joe.see("@@", "At round table, Ann smiles")
    wizard.see("+places", "round table .*(Joe and Ann|Ann and Joe)", no=["smiles"])
    wizard.see("+join 1", "no free seat")
    joe.see("look", "Places to sit: .1. round table, .2. bench", "At round table: (Joe and Ann|Ann and Joe)", no=["At bench"])
    ann.see("+join bench", "You join bench")
    joe.see("look", "At round table: Joe\\s", "At bench: Ann")
    joe.see("+place/remove 1", "Removed: round table")
    ann.see("+places", "2. bench .*Ann", no=["round table"])
    ann.see("+depart", "You leave bench")
    joe.see("look", "Places to sit: .2. bench", no=["At bench"])
    joe.see("+place/add the big desk=2", "Added")
    joe.command("think set(here,RESERVED_3:[num(me)])")
    joe.command("@set here/RESERVED_3=visual")
    ann.see("look", ".2. bench, .3. big desk")
    ann.see("+join desk", "You join the big desk")
    ann.see("+places", "1 free +.1 reserved. Ann")
    wizard.see("+join desk", "still free there is reserved")
    joe.see("+join desk", "You join the big desk")
    ann.see("+places", "0 free", no=["reserved"])
    wizard.see("+join desk", "no free seat")
    ann.command("+depart")
    wizard.see("+join desk", "You join the big desk")
    wizard.command("+depart")
    joe.command("+depart")
    joe.see("+place/remove 3", "Removed: the big desk")
    joe.command("&RESERVED_3 here=")

    yield "views"
    joe.see("+view/set window=The [add(1,1)] streets", "window of Bar: set")
    ann.see("+view win", "The 2 streets")
    ann.see("+view/set window=x", "not yours")
    joe.command("&VIEW_FLOOR here=[add(2,2)] tiles")
    joe.command("@set here/VIEW_FLOOR=visual")
    ann.see("+view", "floor, window")
    ann.see("+view floor", r"\[add\(2,2\)\] tiles")
    joe.command("@create Lamp")
    joe.command("drop Lamp")
    joe.see("+view/set lamp/bulb=Hot", "bulb of Lamp: set")
    ann.see("+view lamp/bulb", "Hot")
    joe.see("+view/set win=", "removed")
    ann.see("+view", "Lamp: bulb", no=["window"])

    ann.see("look", "Places to sit: .2. bench", "Look closer: floor")

    yield "wardrobe"
    ann.see("+ds/save face=A round face.", "Saved: face")
    ann.see("+ds/save coat=A blue coat.", "Saved: coat")
    ann.see("+ds/wear face, coat", "You wear: face and coat", "type this line once")
    ann.command(f"@desc me=[u({number('wardrobe')}/LOOK,num(me))]")
    joe.see("look ann", r"A round face\. A blue coat\.")
    ann.see("+ds/off coat", "You wear: face", no=["type this line"])
    joe.see("look ann", r"A round face\.", no=["coat"])
    ann.see("+ds/wear hat", "do not have: hat")

    yield "voices"
    joe.see("+name Wizard", "name of another player")
    joe.see("+name Lord Chantris", "now hear: Lord Chantris")
    joe.command("say hello")
    ann.see("@@", 'Lord Chantris says,? "hello')
    ann.see("+name/who", "Lord Chantris is Joe")
    joe.see("+name/off", "Joe again")
    joe.see("+mutter ann=I will <be there> at noon", "You mutter to Ann")
    ann.see("@@", 'mutters to Ann: "I will be there at noon"')
    wizard.see("@@", 'mutters to Ann: ".*be there', no=["{", "<"])
    joe.see("+mutter bob=x", "Nobody by that name")

    yield "ways and doors"
    joe.command("@open Door;north;n")
    cellar = wizard.value("create(Cellar,10,r)")
    wizard.command(f"@parent {cellar}={number('room_parent')}")
    wizard.command(f"@set {cellar}=NAVIGABLE")
    wizard.command(f"@chown {cellar}=*Joe")
    joe.command(f"@link door={cellar}")
    joe.command(f"@parent door={number('door_parent')}")
    joe.see("+compass", "Cellar|Door")
    joe.see(f"@open/location {cellar}=Door;south;s={room}", "")
    wizard.command(f"@tel me={cellar}")
    back = wizard.value(f"first(lexits({cellar}))")

    if not back.startswith("#-"):
        wizard.command(f"@parent {back}={number('door_parent')}")

    ann.see("+path cellar", "To go to Cellar: Door")
    joe.see("+path/add The Deep", "called the_deep")
    wizard.see("+path nowhere at all", "do not know where")
    joe.see("+lock door", "You lock the door")
    ann.see("door", "The door is locked")
    ann.see("+unlock door", "do not have the key")
    ann.see("+knock door", "You knock")
    wizard.see("@@", "Somebody knocks")
    joe.see("+key/add door=ann", "Ann now opens this door")
    joe.see("+keys door", "keys of this door: Ann")
    ann.see("+unlock door", "You unlock the door")
    joe.see("+shout Hey", "You shout")
    ann.see("door", "You open the door", "Cellar")
    wizard.command(f"@tel *Ann={room}")

    yield "groups"
    joe.see("+group/create eagles=Pilots", "Only the staff")
    wizard.see("+group/create eagles=The Pilots", "Group created: eagles")
    ann.see("+group/join eag", "Ask one of its leaders: Wizard")
    wizard.see("+group/add eagles=joe", "Joe is now a member")
    wizard.see("+group/rank eagles/joe=Captain", "Joe in The Pilots: Captain")
    wizard.see("+group/open eagles", "Everybody can now join")
    ann.see("+group/join eag", "Ann joins The Pilots")
    ann.see("+group eagles", "Ann .*Member", "Joe .*Captain", "Wizard .*leader")
    ann.see("+group/remove eagles=joe", "do not lead")
    ann.see(f"think <[u({number('groups')}/IS_MEMBER,eagles,%#)][u({number('groups')}/IS_MEMBER,nothing,%#)]>", "<10>")
    ann.see("+group/leave eagles", "Ann leaves")
    wizard.see("+group/delete eagles", "Group deleted")
    ann.see("+groups", "no group yet")

    yield "ranks"
    ranks = number("ranks")
    ann.see("+ranks", "no ranks yet", no=["rank/names"])
    ann.see(f"think <[u({ranks}/AT_LEAST,%#,0)][u({ranks}/TITLE_OF,%#)]>", "<0>")
    ann.see("+rank/names A|B", "Only the staff")
    wizard.see("+rank/names Visitor|Crew||crew|Section Chief|Commander", "Visitor, Crew, Section Chief, Commander")
    ann.see("+ranks", "0. Visitor", "3. Commander", "You are: Visitor")
    ann.see("+rank ann=commander", "Only the staff and .*Commander")
    wizard.see("+rank joe=sec", "Joe is now: Section Chief")
    joe.see("@@", "gives you a rank: Section Chief")
    wizard.see("+rank joe=9", "no such rank")
    wizard.see("+rank joe=*", "no such rank")
    wizard.see("+rank nobody=crew", "Who is that")
    wizard.see("+rank joe=3", "Joe is now: Commander")
    joe.see("+rank joe=crew", "cannot give up")
    joe.see("+rank ann=crew", "Ann is now: Crew")
    ann.see("+rank joe", "Joe: Commander")
    ann.see("+finger joe", "Rank: +Commander")
    ann.see(f"think <[u({ranks}/RANK_OF,%#)][u({ranks}/AT_LEAST,%#,crew)][u({ranks}/AT_LEAST,%#,section chief)][u({ranks}/AT_LEAST,%#,nothing)]>", "<1100?>")
    wizard.see("+rank/names Low|High", "Low, High")
    ann.see("+ranks", "You are: High")
    wizard.command(f"&NAMES {ranks}=")

    yield "friends and hours"
    ann.see("+watch bill", "Who is that")
    ann.see("+watch joe", "told when Joe comes")
    joe.command("@@")
    joe.sock.sendall(b"QUIT\r\n")
    ann.see("@@", "Joe is gone")
    joe = Player("127.0.0.1", port, "Joe", PASSWORD)
    ann.see("@@", "Joe is here")
    ann.see("+watch/off joe", "no longer watch Joe")
    ann.see("+online", "Nothing is known")
    wizard.command(f"@trigger {number('friends')}/TICK")
    ann.see("+online joe", r"=+ +100%", r"0%")
    ann.see("+online", r"=+ +[345]")
    joe.see("+online/hide", "no longer counted")
    ann.see("+online joe", "Nothing is known")

    yield "ambience"
    ann.see("+ambience/add x", "not yours")
    joe.see("+ambience/add Rain | wind; [add(1,1)] drops.", "Added")
    joe.see("+ambience/every 1", "every 1 min")
    joe.see("+ambience", r"1\. Rain / wind; 2 drops\.")
    ann.see("+ambience/off", "silent for you")
    wizard.command(f"@trigger {number('ambience')}/TICK")
    joe.see("@@", "Rain / wind")
    ann.see("+ambience/on", "again", no=["Rain"])
    joe.see("+ambience/remove 1", "Removed")

    yield "comments"
    ann.see("+comment The door | is stuck", "Thank you")
    ann.see("+comments", "not yours")
    joe.see("+comments/all", r"Bar +1 ")
    joe.see("+comments", "Ann, .*", "The door / is stuck")
    joe.see("+comments/clear", "are gone")

    yield "passing rooms"
    owner = wizard.value(f"owner({number('rooms')})")
    model = wizard.value("create(Models,10)")
    wizard.command(f"@chown {model}={owner}")

    for name, value in (("RNAME_SIT", "$Color Room"), ("RDESC_SIT", "A $tool for the $type, $color."), ("P_COLOR", "red|blue"), ("P_TYPE", "guard|servant"),
                        ("P_TOOL", "sword|broom"), ("LINK_SIT", "type tool"), ("MODEL_ROOMS", "x")):
        wizard.command(f"&{name} {model}={value}")

    joe.see("+room", "no passing room here")
    hall = wizard.value("create(Hall,10,r)")
    wizard.command(f"&MODEL_ROOMS {hall}={model}")
    wizard.command(f"@chown {hall}={owner}")
    wizard.command(f"@tel *Ann={hall}")

    for _ in range(4):
        ann.see("+room/test", "Name: (Red|Blue) Room", "A (sword for the guard|broom for the servant), (red|blue)")

    name = re.search("way in: (Red|Blue) Room", ann.see("+room", "way in"))[1]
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

    for text in ("$help {}", "+who {}", "+where {}", "+finger {}", "+finger/set plan={}", "+finger/set {}=x", "+finger/clear {}", "+finger joe", "+last {}",
                 "+place/add {}=1", "+places", "+place {}", "+join {}", "+join 2", "+tt {}", "+depart", "+place/remove {}", "+view/set hole={}", "+view/set {}=x",
                 "+view", "+view hole", "+view {}", "+view/set hole=", "+ds/save hat={}", "+ds/save {}=x", "+ds/wear {}", "+ds/wear hat", "+ds", "+ds/show hat", "+ds/show {}",
                 "+ds/add {}", "+ds/off {}", "+ds/delete {}", "+name {}", "+name", "+name/who", "+name {{{}", "say {}", "+name/off", "+mutter ann={}", "+mutter ann=<{}>", "+mutter ann=:{}", "+mutter {}=x",
                 "+shout {}", "+path {}", "+path/add {}", "+path", "+path/remove {}", "+lock {}", "+unlock {}", "+knock {}", "+keys {}", "+key/add door={}",
                 "+key/add {}=x", "+key/remove door={}", "+rank {}", "+rank {}=1", "+rank me={}", "+rank/names {}", "+group {}", "+gwho {}", "+group/join {}", "+group/create {}=x", "+group/add {}=x", "+watch {}",
                 "+watch/off {}", "+online {}", "+ambience/add {}", "+ambience", "+ambience/every {}", "+ambience/remove {}", "+ambience/remove 1", "+comment {}",
                 "+comments", "+comments/clear", "look me", "look"):
        for player in (joe,):
            player.command(text.replace("{}", code))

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

    yield "data of destroyed players"
    ann.see("+finger/set plan=Leave", "Plan: Leave")
    who = number("who")
    before = wizard.value(f"words(lattr({who}/DP_*))")
    wizard.command("@destroy/override/instant *Ann")
    wizard.command(f"@trigger {who}/CLEAN_WEEK")
    time.sleep(0.3)

    if int(wizard.value(f"words(lattr({who}/DP_*))")) != int(before) - 1:
        raise Failure("the data of a destroyed player are still there")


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
                    wizard.see("+group/create eagles=Kept", "Group created")
                elif turn == 2:
                    wizard.see("+groups", "Kept")
                    wizard.see("+group/delete eagles", "Group deleted")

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

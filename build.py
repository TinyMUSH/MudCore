#!/usr/bin/env python3
"""
Build MudCore from the files of src/.

    build.py flatfile mudcore.flat          a new game, to load with netmush --load-flatfile
    build.py install HOST PORT NAME         add MudCore to a game, or bring it up to date
    build.py check                          read the sources, and look for mistakes

The password of NAME is read from MUDCORE_PASSWORD, or asked. docs/INSTALL.md
explains both, and docs/SOURCES.md the format of the sources.
"""

import argparse
import getpass
import os
import pathlib
import re
import socket
import sys
import time

HERE = pathlib.Path(__file__).resolve().parent
VERSION = (HERE / "VERSION").read_text().strip()
REFERENCE = re.compile(r"#\{(\*|[a-z][a-z0-9_]*)\}")
ANSI = re.compile(r"\x1b\[[0-9;:]*m")

# Attributes that build.py sets by itself
KEY, NUMBER, NAMES = "MUDCORE_KEY", "MUDCORE_VERSION", "MUDCORE_ATTRS"


class Object:
    """An object of the sources."""

    def __init__(self, key, name, where):
        self.key, self.name, self.where = key, name, where
        self.fields = {"type": "thing", "in": "storage", "flags": "", "powers": ""}
        self.attributes = {}  # name: (value, flags)


def read_sources(directory=HERE / "src"):
    """All the objects of the sources, by key."""
    objects = {}

    for path in sorted(directory.glob("*.mush")):
        thing = attribute = None

        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            where = f"{path.name}:{number}"

            if not line.strip() or line.startswith("#"):
                continue

            if line.startswith("@object "):
                match = re.fullmatch(r'@object ([a-z][a-z0-9_]*) "([^"]+)"', line)

                if not match or match[1] in objects:
                    sys.exit(f"{where}: bad or repeated object: {line}")

                thing = objects[match[1]] = Object(match[1], match[2], where)
                attribute = None
            elif not thing:
                sys.exit(f"{where}: no object yet")
            elif line.startswith("@"):
                name, _, value = line[1:].partition(" ")
                thing.fields[name] = value.strip()
                attribute = None
            elif line.startswith("&"):
                match = re.fullmatch(r"&([A-Za-z_][A-Za-z0-9_-]*)((?:/[a-z_]+)*)(?: (.*))?", line)

                if not match or match[1].upper() in thing.attributes:
                    sys.exit(f"{where}: bad or repeated attribute: {line}")

                attribute = match[1].upper()
                thing.attributes[attribute] = ((match[3] or "").strip(), match[2].strip("/").replace("/", ","))
            elif line[0] in " \t" and attribute:
                value, flags = thing.attributes[attribute]
                glue = "|" if attribute.startswith("HELP_") and value else ""
                thing.attributes[attribute] = (value + glue + line.strip(), flags)
            else:
                sys.exit(f"{where}: cannot read: {line}")

    return objects


# What the library says for all the systems: see "The Look" in docs/SOURCES.md
SHARED = {"#{core}/HEAD": "SCREEN", "#{core}/FOOT": "SCREEN", "This room is not yours": "NOT_YOURS", "Only the staff can": "NOT_STAFF", "Who is that?": "WHO_IS",
          "Type:": "TIP", "See:": "TIP"}


def without_calls(text, names):
    """The code without these calls, with what is between their parentheses."""
    while match := re.search(rf"(?:{names})[,(]", text):
        depth, end = 1, match.end()

        while end < len(text) and depth:
            if text[end] in "%\\":
                end += 1
            elif text[end] in "([":
                depth += 1
            elif text[end] in ")]":
                depth -= 1

            end += 1

        text = text[:match.start()] + text[end:]

    return text


def check_look(thing, name, value):
    """A system must look like the others. Returns what is wrong in this attribute."""
    wrong = [f'"{text}" is for the library: use #{{core}}/{better}' for text, better in SHARED.items() if text in value]
    code = value.partition(":")[2] if name.startswith("C_") else value
    code = without_calls(code, r"#\{core\}/(?:KEY|TIP|NO_SUCH)|clickable|timefmt")

    if found := re.search(r"(?<![\w$\\])\$[a-z]+(?:/[a-z]+)?(?= |[.,:;)\]]|$)", code):
        wrong.append(f"the command {found[0]} has no color: use #{{core}}/TIP or #{{core}}/KEY")

    return wrong


def check(objects):
    """Mistakes that can be seen without a game."""
    wrong = []

    for thing in objects.values():
        texts = [thing.fields.get(name, "") for name in ("parent", "in", "link", "from")]

        for name, (value, _) in thing.attributes.items():
            where = f"{thing.where}: {thing.key}/{name}"

            if name.capitalize() in STANDARD and name not in USED:
                wrong.append(f"{where}: this name is the one of an attribute of the server")

            if len(name) > 31:
                wrong.append(f"{where}: the name is too long")

            if len(value) > 7500:
                wrong.append(f"{where}: {len(value)} characters are too many")

            for key in REFERENCE.findall(value):
                if key != "*" and key not in objects:
                    wrong.append(f"{where}: unknown object {key}")

            for key, called in re.findall(r"#\{([a-z0-9_]+)\}/([A-Za-z0-9_]+)", value):
                if key in objects and called.upper() not in objects[key].attributes:
                    wrong.append(f"{where}: {key} has no attribute {called}")

            if name.startswith("HELP_"):
                if value.count("|") < 1:
                    wrong.append(f"{where}: a help page needs its command, then its summary")

                continue

            if "TITLE" in thing.attributes:
                wrong += [f"{where}: {text}" for text in check_look(thing, name, value)]

            stack = []

            for character in re.sub(r"\\.|%%|%[()\[\]{}]", "", value):
                if character in "([{":
                    stack.append(character)
                elif character in ")]}" and (not stack or stack.pop() + character not in ("()", "[]", "{}")):
                    wrong.append(f"{where}: a {character} closes nothing")
                    break
            else:
                if stack:
                    wrong.append(f"{where}: {stack[-1]} is not closed")

        for text in texts:
            if text and text not in objects and text not in ("master", "storage", "limbo", "nowhere"):
                wrong.append(f"{thing.where}: unknown object {text}")

    return wrong


def resolve(value, numbers, objects):
    """Replace the references #{key} by the numbers of the objects."""
    def number(match):
        if match[1] == "*":
            return " ".join(f"#{numbers[key]}" for key, thing in objects.items()
                            if key in numbers and "TITLE" in thing.attributes)

        return f"#{numbers[match[1]]}"

    return REFERENCE.sub(number, value)


def own_attributes(thing):
    """The attributes of the sources, and those that tell the installer what it installed."""
    result = dict(thing.attributes)
    result[KEY] = (thing.key, "")
    result[NUMBER] = (VERSION, "")
    result[NAMES] = (" ".join(sorted(thing.attributes)), "")
    return result


# ----------------------------------------------------------------- flatfile

def quote(text):
    text = text.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n").replace("\t", "\\t").replace("\x1b", "\\e")
    return f'"{text}"'


def flatfile(objects):
    """The text of the database of a new game."""
    numbers = {"limbo": 0, "wizard": 1}

    for key in objects:
        numbers.setdefault(key, len(numbers))

    now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    keeper = numbers["keeper"]
    things = [None] * len(numbers)

    def record(key, kind, name, location=-1, owner=keeper, flags="", powers="", link=-1, parent=-1, money=1, attributes=None):
        things[numbers[key]] = {"key": key, "type": kind, "name": name, "location": location, "contents": -1, "exits": -1, "link": link,
                                "next": -1, "owner": owner, "parent": parent, "money": money, "flags": flags, "powers": powers,
                                "attributes": attributes or {}}

    record("limbo", "room", "Limbo", owner=1, money=0,
           attributes={"DESC": ("You are nowhere. Type \"home\" to go back to a place that exists.", "")})
    record("wizard", "player", "Wizard", location=0, owner=1, link=0, money=1000, flags="WIZARD")

    for key, thing in objects.items():
        fields = thing.fields
        kind = fields["type"]
        place = {"master": numbers["master"], "nowhere": -1}.get(fields["in"], numbers.get(fields["in"], -1))

        if kind == "room":
            place, link = -1, -1
        elif kind == "exit":
            place, link = numbers[fields["link"]], -1
        else:
            link = numbers["reception"] if kind == "player" else numbers["storage"]

        attributes = own_attributes(thing)

        if "lock" in fields:
            attributes["INHERITLOCK"] = (fields["lock"], "")

        flags = f"{fields['flags']} {'HAS_STARTUP' if 'STARTUP' in attributes else ''}"
        record(key, kind, thing.name, place, numbers[key] if kind == "player" else keeper, " ".join(flags.split()), fields["powers"], link,
               numbers[fields["parent"]] if "parent" in fields else -1, attributes=attributes)
        things[numbers[key]]["from"] = fields.get("from")

    # The lists of contents and of exits
    for number, item in reversed(list(enumerate(things))):
        if item["type"] == "exit":
            source = things[numbers[item["from"]]]
            item["next"], source["exits"] = source["exits"], number
            item["exits"] = numbers[item["from"]]
        elif item["type"] != "room":
            holder = things[item["location"]]
            item["next"], holder["contents"] = holder["contents"], number

    names = {}

    for item in things:
        for name, (_, flags) in item["attributes"].items():
            if name.capitalize() not in STANDARD:
                names.setdefault(name, 256 + len(names))

    lines = ["+TINYMUSH-DATABASE 1", f"server MudCore {VERSION}", f"date {now}", "charset legacy", f"objects {len(things)}",
             f"next-attribute {256 + len(names)}", "+ATTRIBUTES"]
    lines += [f'attribute {number} "{name}"' for name, number in names.items()]
    lines.append("+OBJECTS")

    for number, item in enumerate(things):
        lines += [f"object {number}", f"type {item['type']}", f"name {quote(item['name'])}"]
        lines += [f"{name} {item[name]}" for name in ("location", "contents", "exits", "link", "next", "owner", "parent", "money")]
        lines += [f"{name} {item[name]}".strip() for name in ("flags", "powers")]
        lines += [f"{name} {now}" for name in ("accessed", "modified", "created")]

        for name, (value, flags) in item["attributes"].items():
            label = name if name in names else name.capitalize()
            lines.append(f"&{label}{f" owner={item['owner']} flags={flags}" if flags else ''} {quote(resolve(value, numbers, objects))}")

        if item["type"] == "player":
            lines.append(f"&*Password {quote(PASSWORD if item['key'] == 'wizard' else '*')}")

        lines.append("end")

    return "\n".join(lines + ["+END", ""]), numbers


# The password of a new TinyMUSH, for its wizard. "*" is the one of a player that nobody can be
PASSWORD = "$6$mudcore$NCuUu/LXAoQ/I7mMFhrExQlwEieQz8YFI3aET1mid9naERM5fgIBMIdzNm1iuuChmmBUkKq9ViX6ZG9qxGx.3."

# The attributes that the server already has. The sources use some of them, but cannot take their names for something else
STANDARD = {name.capitalize() for name in """
    AAHEAR ACLIENTDATA ACLONE ACONNECT ADESC ADFAIL ADISCONNECT ADROP AEFAIL AENTER AFAIL AGFAIL AHEAR AKILL ALEAVE
    ALFAIL ALIAS ALLOWANCE AMAIL AMHEAR AMOVE APAY ARFAIL ASUCC ATFAIL ATOFAIL ATPORT AUFAIL AUSE AWAY BUILDWARNINGS
    CHARGES CHOWNLOCK COMMENT CONFORMAT CONTROLLOCK COST DAILY DARKLOCK DEFAULTLOCK DESC DESTROYER DFAIL DROP DROPLOCK
    EALIAS EFAIL ENTER ENTERLOCK EXITFORMAT EXITTO FAIL FILTER FOLLOWLOCK FORWARDLIST GFAIL GIVELOCK HEARDLOCK HEARSLOCK
    HTDESC IDESC IDLE INFILTER INHERITDROPLOCK INHERITENTERLOCK INHERITGIVELOCK INHERITLEAVELOCK INHERITLOCK
    INHERITRECEIVELOCK INHERITSPEECHLOCK INHERITTELOUTLOCK INHERITTPORTLOCK INHERITUSELOCK INPREFIX KILL KNOWNLOCK
    KNOWSLOCK LALIAS LAST LASTIP LASTPAGE LASTSITE LEAVE LEAVELOCK LFAIL LINKLOCK LISTEN LOGINDATA MAILCURF MAILFLAGS
    MAILFOLDERS MAILMSG MAILSUB MAILSUCC MAILTO MOVE MOVEDLOCK MOVESLOCK NAME NAMEFORMAT NEWOBJS ODESC ODFAIL ODROP
    OEFAIL OENTER OFAIL OGFAIL OKILL OLEAVE OLFAIL OMOVE OPAY OPENLOCK ORFAIL OSUCC OTFAIL OTOFAIL OTPORT OUFAIL OUSE
    OXENTER OXLEAVE OXTPORT PAGEGROUP PAGELOCK PARENTLOCK PAY PREFIX PROGCMD PROPDIR QUEUEMAX QUOTA RECEIVELOCK REJECT
    RFAIL RQUOTA RUNOUT SEMAPHORE SEX SIGNATURE SPEECHFORMAT SPEECHLOCK STARTUP SUCC TELOUTLOCK TFAIL TIMEOUT TOFAIL
    TPORT TPORTLOCK UFAIL USE USELOCK USERLOCK VA VB VC VD VE VF VG VH VI VJ VK VL VM VN VO VP VQ VR VRML_URL VS VT VU
    VV VW VX VY VZ""".split()}
USED = set("""ACONNECT ADISCONNECT CONFORMAT DESC EXITFORMAT FAIL NAMEFORMAT ODROP OFAIL OSUCC SPEECHFORMAT STARTUP SUCC""".split())


# ---------------------------------------------------------------- installer

class Game:
    """A session by Telnet, as a player."""

    def __init__(self, host, port, name, password):
        self.sock = socket.create_connection((host, port), 30)
        self.data, self.count = b"", 0
        self.sock.sendall(f"connect {quote(name) if ' ' in name else name} {password}\r\n".encode())
        time.sleep(0.5)
        answer = self.command("think player [num(me)]")

        if not any(re.search(r"player #\d+", line) for line in answer):
            sys.exit("The game refused the connection. Check the name and the password.")

    def command(self, text):
        """Run a command, and return the lines of its answer."""
        self.count += 1
        end = f"--mudcore-{os.getpid()}-{self.count}--"
        self.sock.sendall(f"{text}\r\nthink {end}\r\n".encode())

        while end.encode() not in self.data:
            received = self.sock.recv(65536)

            if not received:
                sys.exit("The game closed the connection.")

            self.data += received

        answer, _, rest = self.data.partition(end.encode())
        self.data = rest.lstrip(b"\r\n")
        answer = re.sub(rb"\xff[\xfb-\xfe].|\xff[^\xfa]", b"", answer)
        return [ANSI.sub("", line) for line in answer.decode("utf-8", "replace").replace("\r", "").split("\n") if line]

    def value(self, text):
        """The value of an expression."""
        return " ".join(self.command(f"think <<[{text}]>>")).partition("<<")[2].rpartition(">>")[0]


def find(game, key):
    """The objects that are this one of MudCore. Their children have its attributes too, but not of their own."""
    text = game.value(f"search(eval=\\[and\\(hasattr\\(##,{KEY}\\),strmatch\\(get\\(##/{KEY}\\),{key}\\)\\)\\])")
    return [word for word in text.split() if re.fullmatch(r"#\d+", word)]


def install(game, objects, say=print):
    """Create or update the objects. Returns the commands that only a wizard can type."""
    objects = {key: thing for key, thing in objects.items() if thing.fields.get("only") != "new"}
    numbers, wizard = {}, {}

    for key in objects:
        # An object can have had another key in an older version: @was
        found = find(game, key) or (find(game, objects[key].fields["was"]) if "was" in objects[key].fields else [])

        if len(found) > 1:
            sys.exit(f"Several objects are the {key} of MudCore: {' '.join(found)}. Destroy those that are too many.")

        if found:
            numbers[key] = int(found[0][1:])

    for key, thing in objects.items():
        if key not in numbers:
            kind = {"room": "r", "thing": "t"}[thing.fields["type"]]
            number = game.value(f"create({thing.name},10,{kind})")

            if not re.fullmatch(r"#\d+", number):
                sys.exit(f"Cannot create {thing.name}: {number}")

            numbers[key] = int(number[1:])
            game.command(f"&{KEY} {number}={key}")
            say(f"{thing.name}: created, {number}")

    for key, thing in objects.items():
        number = f"#{numbers[key]}"
        attributes = own_attributes(thing)

        if "was" in thing.fields:
            game.command(f"@name {number}={thing.name}")

        for name in set(game.value(f"get({number}/{NAMES})").split()) - set(attributes):
            game.command(f"&{name} {number}=")

        texts = {name: resolve(value, numbers, objects) for name, (value, _) in attributes.items()}

        for name, text in texts.items():
            # Without a value in the sources, it is a place for data: an update must not erase them
            if text or not game.value(f"hasattr({number},{name})") == "1":
                game.command(f"&{name} {number}={text}")

            for flag in filter(None, attributes[name][1].split(",")):
                game.command(f"@set {number}/{name}={flag}")

        lengths = game.value(f"iter({' '.join(texts)},strlen(get({number}/%i0)))").split()

        for (name, text), length in zip(texts.items(), lengths, strict=True):
            if text and length != str(len(text)):
                sys.exit(f"{number}/{name} was not set as it should be.")

        for flag in thing.fields["flags"].split():
            game.command(f"@set {number}={flag}")

        if "lock" in thing.fields:
            game.command(f"@lock/inherit {number}={thing.fields['lock']}")

        if "parent" in thing.fields:
            game.command(f"@parent {number}=#{numbers[thing.fields['parent']]}")

        if thing.fields["type"] == "thing":
            if thing.fields["in"] == "master":
                # Only wizards can read config(master_room): an object is new if its owner still has it
                if game.value(f"strmatch(loc({number}),num(me))") == "1":
                    wizard.setdefault("@tel ##=[config(master_room)]", []).append(number)
            elif "storage" in numbers:
                # Its home too: this is where the mover comes back, and not where its owner lives
                for place, command in ("home", "@link"), ("loc", "@tel"):
                    if game.value(f"{place}({number})") != f"#{numbers['storage']}":
                        game.command(f"{command} {number}=#{numbers['storage']}")

        for power in thing.fields["powers"].split():
            if game.value(f"haspower({number},{power})") != "1":
                wizard.setdefault(f"@power ##={power}", []).append(number)

        say(f"{thing.name}: {len(thing.attributes)} attributes")

    # At the end: the clocks of the systems need all of them
    for key, thing in objects.items():
        if "STARTUP" in thing.attributes and key in numbers:
            game.command(f"@trigger #{numbers[key]}/STARTUP")

    return [f"@dolist {' '.join(numbers)}={{{command}}}" for command, numbers in wizard.items()]


def main():
    parser = argparse.ArgumentParser(description="Build MudCore")
    parser.add_argument("--version", action="version", version=f"MudCore {VERSION}")
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("check", help="look for mistakes in the sources")
    one = commands.add_parser("flatfile", help="write the database of a new game")
    one.add_argument("file", type=pathlib.Path)
    two = commands.add_parser("install", help="add MudCore to a game")
    two.add_argument("host")
    two.add_argument("port", type=int)
    two.add_argument("name", help="the player who will own the objects")
    args = parser.parse_args()
    objects = read_sources()
    wrong = check(objects)

    if wrong:
        sys.exit("\n".join(wrong))

    if args.action == "check":
        print(f"MudCore {VERSION}: {len(objects)} objects, {sum(len(thing.attributes) for thing in objects.values())} attributes")
    elif args.action == "flatfile":
        text, numbers = flatfile(objects)
        args.file.write_text(text, encoding="utf-8")
        print(f"{args.file}: {len(numbers)} objects. The configuration needs:\n\nmaster_room\t\t{numbers['master']}\n"
              f"player_starting_room\t{numbers['welcome']}\nplayer_starting_home\t{numbers['reception']}\ndefault_home\t\t{numbers['reception']}")
    else:
        password = os.environ.get("MUDCORE_PASSWORD") or getpass.getpass()
        wizard = install(Game(args.host, args.port, args.name, password), objects)

        if wizard:
            print("\nA wizard must now type:\n\n" + "\n".join(wizard))


if __name__ == "__main__":
    main()

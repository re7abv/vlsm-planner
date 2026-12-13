# Smart VLSM Planner

I built this while studying CCNA. I had just finished the VLSM lesson and
kept mixing up block size, usable hosts and the number of subnets, so I
wrote a small program to check my answers instead of redoing the same
calculations on paper.

It is plain Python (Tkinter from the standard library). There is nothing
to install.

![VLSM Planner](screenshot.png)

![Network topology](screenshot-topology.png)

![Problems / Self-Test](screenshot-problems.png)

![Subnetting Trainer](screenshot-trainer.png)

![IP Analyzer manual check](screenshot-analyzer.png)

## What is in it

**VLSM Planner.** Type a base network and how many hosts each department
needs, one per line. It allocates the largest subnet first and shows the
network, prefix, mask, usable range, broadcast and wasted addresses for
each department. The plan can be exported as CSV or PDF.

**Problems / Self-Test.** This is the part I use most. It generates a
problem (Easy, Medium or Hard) with the base network and the host
requirement for every department. I fill in hosts, valid hosts, network,
prefix, mask, gateway, first and last usable, broadcast and wasted for
each subnet. "Check all answers" marks every field and gives a score.
"Show solution" prints the working if I get stuck.

**Subnetting Trainer.** One short question at a time: network address,
broadcast, usable hosts, mask or block size. It checks the answer,
keeps score and streak, and lists every question tried underneath with
my answer, the correct answer and whether I got it right. The formulas
are hidden by default; a "Show formulas" button reveals them when I
want a reminder.

**IP Analyzer — Check Your Own.** This is the manual check: I type my
own IP and subnet mask (for example 192.168.10.77 and
255.255.255.192), or just a prefix like /26, press Check, and it shows
everything: prefix, block size, usable hosts, subnets in a /24, mask,
wildcard, network, first and last usable, broadcast and the binary
form. The IP can be left empty to check a mask on its own.

**Network Topology.** A drawing of whatever plan is currently in the
VLSM Planner: the WAN link into the core router, then a switch and
devices for each department, with every link labelled with its subnet
and gateway. Change the base network or the departments and the
drawing follows, even before pressing Calculate. It opens on the
office example below, labelled EXAMPLE, and a "Load office example"
button brings that example back. There is a packet-flow animation
that can be switched off. The topology screenshot above is a
different plan (172.16.4.0/22), to show it is not a fixed picture.

## Formulas I keep forgetting

- Block size = 2^(32 - Prefix)
- Size = 256 - Mask last octet
- Usable hosts = Size - 2
- Mask last octet = 256 - Size
- VLSM: sort largest first; need = hosts + 2
- VLSM size = smallest power of 2 that is >= hosts + 2
- VLSM prefix = 32 - log2(Size)
- Next network = current network + Size
- Wasted = Usable - hosts

## Running it

On Windows, double-click `INSTALL_AND_RUN.bat`. Or run
`python smart_vlsm_planner.py` (Python 3.10 or newer).

## The office example

Base network 192.168.10.0/24, eight departments. 188 of the 256
addresses get used and 68 stay free. This is the plan the program
opens with, and the one in the planner screenshot.

| Department | Hosts | Subnet | Usable range |
|---|---:|---|---|
| Sales | 50 | 192.168.10.0/26 | .1 - .62 |
| Guest Wi-Fi | 28 | 192.168.10.64/27 | .65 - .94 |
| Management | 20 | 192.168.10.96/27 | .97 - .126 |
| IT Department | 14 | 192.168.10.128/28 | .129 - .142 |
| HR | 10 | 192.168.10.144/28 | .145 - .158 |
| Printers/IoT | 8 | 192.168.10.160/28 | .161 - .174 |
| Servers | 6 | 192.168.10.176/29 | .177 - .182 |
| WAN Link | 2 | 192.168.10.184/30 | .185 - .186 |

## Notes

The allocation code rejects overlapping subnets and reports an error if
the departments do not fit in the base network. I checked the example
above by hand against the program output.

Next I want to add router and DHCP configuration output once I reach
those lessons. IPv6 subnetting is not in here yet.

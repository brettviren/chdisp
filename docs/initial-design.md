This package is named `chdisp` and is to provide a Python Click CLI and Python modules to help me make changes to my computer systems when external displays are plugged or unplugged and generally to reconfigure the displays currently plugged.

This is limited to X11 and wayland need not be considered.  

It should not rely on any desktop environment (no gnome, no kde).

Some of the desired features:

- run a `chdisp` subcommand to show discovered connected screens and how chdisp categorizes them.

- enable/disable/configure screens based on a specific host and with "profiles" that are host-generic.

- enable both manual screen changes via a command line call and reactive changes due to screen connect/disconnect 

Some example commands

```
# Print help and sub-command list
$ chdisp
$ chdisp -h  # or --help

# Initialize and re-initialize per-host configuration, writing to config file.
# Optionally give mapping between chdisp display numbers and hardware identifiers.
$ chdisp init [-d 0=eDP-1, ...]

# List detected display ports, their connectivity status, enabled/disabled status and if they are built-in or external
$ chdisp list

# Configure displays to host-specific default based on the set of detected, connected displays.
$ chdisp set

# As above but configure for a given named profile ("above" might place the external display above the built-in one).
$ chdisp -p above  # or --profile above

# Start a daemon that can efficiently check for plug/unplug events and react
$ chdisp start

# Query status of daemon
$ chdisp status

# Stop daemon.
$ chdisp stop

```

Configuration files (XDG based locating)

```
# main config
~/.config/chdisp/conf.toml

# host-specific config found by equiv of `hostname -s` or `hostname -f`
~/.config/chdisp/<host>.toml

```

Configuration is separated between a main `conf.toml` and any host-specific files.  The full configuration is effectively the concatenation of all TOML with later sections overriding earlier sectoins.

The taxonomy of the configuration:

- `[display.<displayname>]` table associates a logical name to a hardware identifier such as xrandr's "output".  It may provides a list of preferred resolutions and a "gravity" that is a cardinal or intercardinal name or abbrev ("north", "n", "southwest", "sw", etc).  The gravity gives the preferred logical location relative to other displays.

- `[profile.<profileame>]` table names has a `displays` list of logical display names to configure when they are physically available / connected.  A disconnected display should not be considered.  The profile may optionally  specify the "resolution" and "gravity" on a per-display basis.

Running `config init` should examine available displays and xrandr "outputs" to form an initial host-specific `profile` named "default" and should add any new `display` entries 


Configuration provides ways to associate a chdisp "display name" to the host-specific hardware identifiers (eg, the "output" name that xrandr uses).  The `config init` command should write a `<host>.toml` that provides a first guess of this.



Profiles are written in terms of 


A `[profile.<name>]` names a profile with constraint rules that govern final configuration.  A proposal for how this configuration should express relative placement and per-display resolution and other options is needed.

A `[display.<name>]` section gives a logical name to a physical display device.  It can define a `screen` number which is the X screen abstraction (eg, xrandr's `--screen` option) and an `output` string naming the output device (eg again as in xrandr's `--output` option).  It can provide `allowed` listing the display resolutions to consider.  A `gravity` option that names a cardinal or intercardinal direction spelled out or abbreviated (eg "north", "s", "ne") that indicates the preferred logical location of the physical display relative to any others.  A 


Each "profile", including a default is specified in host-generic way and not using host-specific identifiers.  Eg, "eDP-1" may be the built-in video name on one computer while on another it may be "HDMI-0".  Likewise, external video names differ.  The configuration should be written in generic terms that `chdisp` can map to concrete devices on a per-host basis.  Let's pick a convention that labels DISP0, DISP1, DISP2, etc are used.  `chdisp`


 are used with DISP0 being "built in" or otherwise "main".  This labeling can be ambiguous as some "built in" graphics cards may have multiple displays and which one is considered 

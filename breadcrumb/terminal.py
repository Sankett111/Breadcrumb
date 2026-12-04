import os
import sys

Banner = r'''
______                    _ _____                      _     
| ___ \                  | /  __ \                    | |    
| |_/ /_ __ ___  __ _  __| | /  \/_ __ _   _ _ __ ___ | |__  
| ___ \ '__/ _ \/ _` |/ _` | |   | '__| | | | '_ ` _ \| '_ \ 
| |_/ / | |  __/ (_| | (_| | \__/\ |  | |_| | | | | | | |_) |
\____/|_|  \___|\__,_|\__,_|\____/_|   \__,_|_| |_| |_|_.__/

 '''


def supports_color():
    if not sys.stdout.isatty() or "NO_COLOR" in os.environ or os.environ.get("TERM") == "dumb":
        return False
    if os.name != "nt":
        return True
    import ctypes
    import msvcrt

    # A Windows console can be interactive while still printing ANSI codes literally.
    try:
        handle = ctypes.c_void_p(msvcrt.get_osfhandle(sys.stdout.fileno()))
        mode = ctypes.c_ulong()
        if ctypes.windll.kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
            return bool(mode.value & 0x0004)  # ENABLE_VIRTUAL_TERMINAL_PROCESSING
    except (OSError, ValueError):
        pass
    return False


def accent(text, code):
    if supports_color():
        return f"\033[{code}m{text}\033[0m"
    return text


def welcome(commands):
    print(accent(Banner, '36'))
    groups = (
        ("Daily use", ("save", "resume", "handoff")),
        ("Project", ("scan", "status", "verify")),
        ("Setup & notes", ("init", "checkpoint", "history", "completion")),
    )
    width = max(map(len, commands))
    for title, names in groups:
        print(f"\n  {title}")
        for name in names:
            print("    " + accent(name.ljust(width), "36") + "    " + commands[name])
    print("\n  > " + accent('breadcrumb save "Test empty input"', "36"))
    print("  > " + accent("breadcrumb resume", "36"))


def powershell_completion(parsers):
    print("Register-ArgumentCompleter -Native -CommandName breadcrumb -ScriptBlock {")
    print("    param($wordToComplete, $commandAst, $cursorPosition)")
    print("    $options = @{")
    for name, parser in parsers.items():
        flags = [flag for action in parser._actions for flag in action.option_strings]
        print(f"        '{name}' = @(" + ", ".join(f"'{flag}'" for flag in flags) + ")")
    print("""    }
    $parts = @($commandAst.CommandElements | Where-Object { $_.Extent.StartOffset -lt $cursorPosition })
    $choices = $options.Keys
    if ($parts.Count -ge 2 -and $parts[1].Extent.EndOffset -lt $cursorPosition) {
        if ($parts.Extent.Text -contains '--') { return }
        $choices = $options[$parts[1].Extent.Text]
    }
    $choices | Where-Object { $_ -and $_.StartsWith($wordToComplete, 'OrdinalIgnoreCase') } |
        Sort-Object | ForEach-Object { [System.Management.Automation.CompletionResult]::new($_) }
}""")

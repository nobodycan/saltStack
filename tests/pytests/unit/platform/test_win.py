import subprocess

import pytest

import salt.utils.platform

if salt.utils.platform.is_windows():
    from salt.platform import win

pytestmark = [
    pytest.mark.windows_whitelisted,
    pytest.mark.skip_unless_on_windows,
]


@pytest.mark.parametrize(
    "command, expected",
    [
        ("whoami", 'cmd.exe /c "whoami"'),
        ("cmd /c hostname", 'cmd.exe /c "cmd /c hostname"'),
        ("echo foo", 'cmd.exe /c "echo foo"'),
        ('cmd /c "echo foo"', 'cmd.exe /c "cmd /c ""echo foo"""'),
        ("icacls 'C:\\Program Files'", "cmd.exe /c \"icacls 'C:\\Program Files'\""),
        (
            "icacls 'C:\\Program Files' && echo 1",
            "cmd.exe /c \"icacls 'C:\\Program Files' && echo 1\"",
        ),
        (
            ["secedit", "/export", "/cfg", "C:\\A Path\\with\\a\\space"],
            'cmd.exe /c "secedit /export /cfg ""C:\\A Path\\with\\a\\space"""',
        ),
        (
            ["C:\\a space\\a space.bat", "foo foo", "bar bar"],
            'cmd.exe /c """C:\\a space\\a space.bat"" ""foo foo"" ""bar bar"""',
        ),
        (
            '''echo "&<>[]|{}^=;!'+,`~ "''',
            'cmd.exe /c "echo ""&<>[]|{}^=;!\'+,`~ """',
        ),
    ],
)
def test_prepend_cmd(command, expected):
    """
    Test that the command is prepended with ``cmd /c`` and the payload is quoted
    for ``CreateProcess`` / ``CreateProcessWithTokenW`` command-line parsing.
    """
    win_shell = "cmd.exe"
    result = win.prepend_cmd(win_shell, command, quote_c_payload=True)
    assert result == expected


def test_prepend_cmd_unquoted_payload():
    """
    Subprocess / ``TimedProc`` path: no outer ``_cmd_exe_cswitch_quoted_argument`` wrap.
    """
    # ``python_shell``-style: raw /c tail (``echo`` with internal quotes must not
    # be re-wrapped by ``list2cmdline``).
    assert win.prepend_cmd("cmd.exe", "echo foo", quote_c_payload=False) == (
        "cmd.exe /c echo foo"
    )
    # ``runas`` + no ``python_shell``: one path with spaces is one token.
    spaced_path = r"C:\a b\x.bat"
    assert win.prepend_cmd(
        "cmd.exe",
        spaced_path,
        quote_c_payload=False,
        msvc_quote_bare_path_string=True,
    ) == "cmd.exe /c " + subprocess.list2cmdline([spaced_path])

    result = win.prepend_cmd("cmd.exe", ["whoami.exe", "/all"], quote_c_payload=False)
    expected = "cmd.exe /c whoami.exe /all"
    assert result == expected

    # ``|``/``&`` must not be passed as one list2cmdline token (breaks pipes).
    compound = r'C:\x\p.bat | find /c /v ""'
    assert win.prepend_cmd("cmd.exe", compound, quote_c_payload=False) == (
        f"cmd.exe /c {compound}"
    )

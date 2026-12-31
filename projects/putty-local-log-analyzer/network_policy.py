"""Privacy-safe proxy presence checks. Never reveal proxy URLs or credentials."""
import os

def proxy_summary():
    summary = {"environment_proxy_present": any(os.environ.get(k) for k in
        ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy")),
        "windows_manual_proxy_enabled": False, "windows_pac_present": False,
        "windows_auto_detect": "not read / unknown", "windows_settings_read": False}
    if os.name == "nt":
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\Internet Settings") as key:
                def value(name):
                    try:
                        return winreg.QueryValueEx(key, name)[0]
                    except FileNotFoundError:
                        return None
                summary["windows_manual_proxy_enabled"] = bool(value("ProxyEnable"))
                summary["windows_pac_present"] = bool(value("AutoConfigURL"))
                # No proxy server/PAC URL is returned. Full WinINET auto-detect
                # lives in connection blobs and is not inferred from a missing flag.
                summary["windows_settings_read"] = True
        except OSError:
            pass
    return summary

def proxy_notice():
    s = proxy_summary()
    return ("Analysis route: IPv4 loopback only; external downloads disabled. "
        f"Environment proxy present: {s['environment_proxy_present']}; "
        f"Windows manual proxy enabled: {s['windows_manual_proxy_enabled']}; "
        f"PAC configured: {s['windows_pac_present']}. "
        "PAC resolution/integrated proxy auth are not implemented by this app; "
        "use IT-approved install/download routes. Existing PuTTY proxy settings unchanged.")
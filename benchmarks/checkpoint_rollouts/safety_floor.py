"""Defer to the native move when its proposed replacement retains observed king risk."""


def clean_challenger(native_challenger):
    def challenger(row, config):
        action = native_challenger(row, config)
        if action is None or row["kingGuard"]["counts"][action][1] != 0:
            return None
        return action

    return challenger

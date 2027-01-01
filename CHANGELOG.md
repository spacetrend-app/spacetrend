# Changelog

## 1.0.1

Response to the review of 1.0.0. The review report names the symptoms, not their cause. The
situations marked * were reproduced on Ubuntu 22.04 and made 1.0.0 fail.

- Start: works when `/tmp/api` does not exist yet, as after a restart of the NAS*; when TOS has
  not registered the unit yet*; when `config.ini` can only be read by TOS*; when the app user is
  created after unpacking*; and after many starts within a minute*.
- The socket is created again if something deletes it.
- Page: its files are part of the package and no longer depend on unpacking. No CPU or disk
  throttling of the service; only the scan runs at low priority.
- Removal deletes everything the app created, including the history. An update keeps it.
- Permissions: program, page and unit belong to root and are read-only for the service. `data`
  and `logs` can be opened by the app user only.
- Full privacy policy in [PRIVACY.md](PRIVACY.md), a summary in Settings, and a button that
  deletes all history and settings.

## 1.0.0

- Initial version.

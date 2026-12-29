"""The outside detection services ductus can ask, one file each.

A provider file defines ``SERVICE``, a :class:`ductus.services.base.Service`, and
nothing else is needed: :data:`ductus.outside.SERVICES` is built from :data:`PROVIDED`.
Adding a provider is a new file here and one line below. Permission, limits, anchoring,
failure and disclosure are in :mod:`ductus.outside`, the same for all of them; the
design, and the providers left open with what each would need, is
``misc/docs/provider-facade-decision.md``.

Importing this package imports no HTTP client: a request is only built, never sent,
until :mod:`ductus.outside` hands it to a transport.

>>> [s.name for s in PROVIDED]
['pangram', 'gptzero']
"""

from ductus.services import gptzero, pangram
from ductus.services.base import Service

#: In the order they are offered: the one ductus recommends first.
PROVIDED: tuple[Service, ...] = (pangram.SERVICE, gptzero.SERVICE)

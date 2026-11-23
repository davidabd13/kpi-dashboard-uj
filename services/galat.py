class GagalValidasi(Exception):
    """Pesan aman untuk ditampilkan langsung ke pengguna."""


class TidakBerwenang(Exception):
    """Pengguna mencoba mengakses data di luar haknya."""

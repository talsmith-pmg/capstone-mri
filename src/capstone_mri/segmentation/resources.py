"""Conservative sampled backend memory accounting; Slurm supplies the hard limit."""
import subprocess


def process_group_rss(pgid):
    """Sum RSS bytes for the backend session's process group, including children.

    Shared pages may be counted more than once. Processes changing their group
    and peaks between samples are not covered; this is not cgroup accounting.
    """
    result = subprocess.run(['ps', '-e', '-o', 'pgid=,rss='],
                            capture_output=True, text=True, check=True)
    total = 0
    for line in result.stdout.splitlines():
        group, rss_kib = map(int, line.split())
        if group == pgid:
            total += rss_kib * 1024
    return total

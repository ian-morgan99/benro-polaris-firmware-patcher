"""Run the real HTTP telemetry scheduler with a fake controller clock."""
from pathlib import Path
import subprocess


def test_idle_identity(tmp_path):
    source = Path("container/astro/polaris-httpd.c").read_text()
    start = source.index("static double link_reader_until;")
    end = source.index("\n}", start)+2
    reader = source.split('if (!strcmp(path, "/api/link")) {')[1].split("const plink_stats_t")[0]
    c = tmp_path / "poll.c"
    c.write_text("""
#include <assert.h>
#define PLINK_UP 1
static double now;
static int sent[800];
static int plink_status(void) {return 1;}
static double plink_now_ms(void) {return now;}
static void plink_send(int code,int type,char *args){++sent[code];}
""" + source[start:end] + """
int main(void) {
    now=31000;
    telemetry_poll();
    assert(sent[778]==1 && !sent[286] && !sent[292]);
""" + reader + """
    telemetry_poll();
    now+=6000;
    telemetry_poll();
    assert(sent[286]==1 && sent[292]==1 && sent[778]==2);
    now+=30000;
    telemetry_poll();
    assert(sent[286]==1 && sent[292]==1 && sent[778]==3);
""" + reader + """
    telemetry_poll();
    assert(sent[286]==2 && sent[292]==2);
}
""")
    subprocess.run(["cc", c, "-o", tmp_path/"poll"], check=True)
    subprocess.run([tmp_path/"poll"], check=True)

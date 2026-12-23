/**
 * syscalls.c — Stubs mínimos para newlib-nano (sem semihosting).
 */
#include <errno.h>
#include <sys/stat.h>
#include <sys/types.h>

extern char _end;
static char *s_heap_end;

void *_sbrk(int incr)
{
    if (s_heap_end == 0) {
        s_heap_end = &_end;
    }
    char *prev = s_heap_end;
    s_heap_end += incr;
    return prev;
}

int _close(int fd)                 { (void)fd; return -1; }
int _fstat(int fd, struct stat *s) { (void)fd; s->st_mode = S_IFCHR; return 0; }
int _isatty(int fd)                { (void)fd; return 1; }
int _lseek(int fd, int p, int w)   { (void)fd; (void)p; (void)w; return 0; }
int _read(int fd, char *b, int l)  { (void)fd; (void)b; (void)l; return 0; }
int _write(int fd, char *b, int l) { (void)fd; (void)b; return l; }
int _kill(int pid, int sig)        { (void)pid; (void)sig; errno = EINVAL; return -1; }
int _getpid(void)                  { return 1; }
void _exit(int status)             { (void)status; while (1) { } }

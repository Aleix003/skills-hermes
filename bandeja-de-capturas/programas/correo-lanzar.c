/* El lanzador del programa estrecho de correo (proyecto Hermes, cierre del día de Jarvis, D-130).
 *
 * Es lo único que deja a Jarvis (usuario hermes) llegar a la llave de Gmail que puede modificar.
 * Se instala como /opt/data/correo/correo-lanzar, del usuario 9001 («correo»), grupo hermes, permisos 4750:
 * al ejecutarlo, pasa a ser del todo el usuario 9001, borra el entorno y arranca SIEMPRE el mismo programa,
 * con el Python del sistema en modo aislado (-I -S): /opt/data/correo/programa/correo.py una.
 * /opt/data es 700 de hermes: el usuario 9001 no puede cruzarla. Por eso el lanzador entra en /opt/data/correo
 * todavía como hermes (el usuario real), abre allí correo.py y solo después pasa del todo a 9001. Python recibe
 * el programa ya abierto (/proc/self/fd/3) y trabaja con rutas relativas a esa carpeta (CORREO_CASA=.), sin
 * cruzar /opt/data. (Python convierte en absoluta la ruta del programa: por eso no basta con una relativa.)
 * No acepta argumentos: la orden va por la entrada estándar, y correo.py solo conoce sus órdenes.
 * Original en el Mac de Aleix (proyecto Hermes, puente/skills-solo-hermes/bandeja-de-capturas/programas/).
 * Se compila en el servidor con: gcc -O2 -Wall -o correo-lanzar correo-lanzar.c
 */
#define _GNU_SOURCE
#include <stdio.h>
#include <unistd.h>
#include <fcntl.h>

#define USUARIO 9001
#define PYTHON "/usr/bin/python3"
#ifndef CASA            /* solo las pruebas lo cambian (-DCASA=...) */
#define CASA "/opt/data/correo"
#endif
#define PROGRAMA "programa/correo.py"
#define FD_PROGRAMA 3

int main(int argc, char **argv) {
    (void)argv;
    if (argc != 1) {
        fprintf(stderr, "correo-lanzar no acepta argumentos: la orden va por la entrada.\n");
        return 2;
    }
    if (geteuid() != USUARIO) {
        fprintf(stderr, "correo-lanzar no tiene su permiso (debe ser del usuario %d, con setuid).\n", USUARIO);
        return 3;
    }
    /* Un momento como el usuario real (hermes) para entrar en la carpeta, que 9001 no alcanza por su ruta. */
    if (seteuid(getuid()) != 0 || chdir(CASA) != 0) {
        perror("chdir");
        return 4;
    }
    int fd = open(PROGRAMA, O_RDONLY | O_NOFOLLOW);
    if (fd < 0) {
        perror("open");
        return 4;
    }
    if (fd != FD_PROGRAMA) {
        if (dup2(fd, FD_PROGRAMA) != FD_PROGRAMA) {
            perror("dup2");
            return 4;
        }
        close(fd);
    }
    /* Del todo 9001: real, efectivo y guardado. Así hermes no puede ni mirarlo ni mandarle señales. */
    if (setresuid(USUARIO, USUARIO, USUARIO) != 0 || geteuid() != USUARIO || getuid() != USUARIO) {
        perror("setresuid");
        return 4;
    }
    char *args[] = {"python3", "-I", "-S", "/proc/self/fd/3", "una", NULL};
    char *entorno[] = {"PATH=/usr/bin:/bin", "LANG=C.UTF-8", "HOME=/opt/data/correo", "CORREO_CASA=.", NULL};
    execve(PYTHON, args, entorno);
    perror("execve");
    return 5;
}

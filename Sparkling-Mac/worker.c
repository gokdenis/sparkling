#include <Python.h>
#include <mach-o/dyld.h>
#include <libgen.h>
#include <limits.h>

// The signed helper accepts an operation, never a Python command or script path.
int main(int argc, char **argv) {
    if (argc < 2 || (strcmp(argv[1], "reader") && strcmp(argv[1], "desktop") &&
                     strcmp(argv[1], "fingerprint"))) return 64;
    char path[PATH_MAX], resolved[PATH_MAX], zip[PATH_MAX], script[PATH_MAX];
    uint32_t length = sizeof(path);
    if (_NSGetExecutablePath(path, &length) || !realpath(path, resolved)) return 1;
    const char *dir = dirname(resolved);
    if (snprintf(zip, sizeof(zip), "%s/../Resources/python313.zip", dir) >= PATH_MAX ||
        snprintf(script, sizeof(script), "%s/../Resources/core/%s.py", dir, argv[1]) >= PATH_MAX) return 1;
    PyPreConfig pre;
    PyPreConfig_InitIsolatedConfig(&pre);
    pre.utf8_mode = 1;
    if (PyStatus_Exception(Py_PreInitialize(&pre))) return 1;
    PyConfig config;
    PyConfig_InitIsolatedConfig(&config);
    config.site_import = config.write_bytecode = config.parse_argv = 0;
    config.module_search_paths_set = 1;
    wchar_t *wide = Py_DecodeLocale(zip, NULL);
    if (!wide) return 1;
    PyStatus status = PyWideStringList_Append(&config.module_search_paths, wide);
    PyMem_RawFree(wide);
    if (PyStatus_Exception(status) ||
        PyStatus_Exception(PyConfig_SetBytesArgv(&config, argc-1, argv+1)) ||
        PyStatus_Exception(PyConfig_SetBytesString(&config, &config.run_filename, script)) ||
        PyStatus_Exception(Py_InitializeFromConfig(&config))) {
        PyConfig_Clear(&config);
        return 1;
    }
    PyConfig_Clear(&config);
    return Py_RunMain();
}

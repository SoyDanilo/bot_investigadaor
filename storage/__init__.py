"""
Módulo: storage/
Propósito: Persistencia de datos. Almacena los resultados diarios para que
           no se pierdan al reiniciar el servidor/PC.

Dos sistemas de almacenamiento:
- json_store: Archivos JSON diarios (legibles, backup fácil)
- sqlite_store: Base de datos SQLite (histórico queryable)
"""

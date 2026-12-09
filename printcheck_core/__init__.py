"""printcheck - checks STL models for 3D printability.

The package is split into small modules:

* ``model``           - data classes for results (Status, CheckResult, Report)
* ``checks``          - the individual printability checks and key metrics
* ``repair``          - simple automatic repair (fill holes, fix normals)
* ``report_terminal`` - coloured terminal report
* ``report_html``     - self-contained HTML report
* ``samples``         - generators for small test models (no patient data)
* ``cli``             - command line interface
"""

__version__ = "0.1.0"

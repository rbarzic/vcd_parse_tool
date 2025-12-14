I want you to plan the development of  a Python script to evaluate capability of the pyvcd Python module.


- python modules : pyvcd, argparse,loguru, typing, rich
- The codebase should favor a functional programming style where possible:
  -  Pure functions that operate on data structures

- main purposes : 
    - automatic or semi-automatic debugging of simulation results
    - analysis of simulation result for coverage, property checking,etc..

    - VCD analysis features (should probably be converted to tools)
      - list signals, with optionnal filtering
      - start time and end time of the vcd file
      - list of (time,value) pairs for a signal or a list of signals, within an optional time window
      - list of (time,value) pairs for a signal or a list of signals, with the list of signals provided by a file - file path provided as an argument, within an optional time window
      - possibility to use pre-existing gtkw files (Gtkwave wave files) to select signals
    - Should avoid reading and decoding the full vcd in memory before 
    - performance is a key point


- python modules : argparse,loguru, typing, rich
- The codebase should favor a functional programming style where possible:
  -  Pure functions that operate on data structures
  - Minimize side effects
  - Immutable data structures where practical
  - Clear function signatures with type hints
  - Separation of I/O and Logic
  - Critical principle : Isolate file I/O operations from business logic
  - File → Data Structure → Processing → Data Structure → File
  
  
- VCD examples:
  - examples/simple_counter.vcd: small example, to be used by the first tests  
  - examples/gpio_test.vcd
  - examples/printf_test.vcd
  - examples/verify_ast_timer.vcd

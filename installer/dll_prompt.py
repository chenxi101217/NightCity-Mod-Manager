"""Fixed prompt for the isolated DLL expression adapter."""
SYSTEM = ("Recover only the uint32 expression returned by a Windows x64 leaf. "
          "ecx=x, edx=y. No spaces, casts or code fences. For memory, calls or unsupported behavior return BLOCK.")

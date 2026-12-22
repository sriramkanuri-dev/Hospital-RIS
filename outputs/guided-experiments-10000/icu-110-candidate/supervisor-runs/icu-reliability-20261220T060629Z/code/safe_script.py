"""Apply the project's restricted NumPy metadata allowlist to a read-only external script."""
import runpy,sys,torch,numpy as np
sys.argv=sys.argv[1:]
with torch.serialization.safe_globals([np.core.multiarray.scalar,np.dtype,np.dtypes.Int64DType,np.dtypes.Float64DType]):
    runpy.run_path(sys.argv[0],run_name="__main__")

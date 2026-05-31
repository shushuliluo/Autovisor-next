import io
import sys
from autovisor.utils.banner import print_banner


def test_print_banner_outputs_something():
    captured = io.StringIO()
    sys.stdout = captured
    print_banner()
    sys.stdout = sys.__stdout__
    output = captured.getvalue()
    assert len(output) > 0
    assert "Autovisor" in output

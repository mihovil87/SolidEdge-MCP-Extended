"""Start the existing Solid Edge server with its original tools and parametric sketches."""
from extension import mcp, register_tool
from extension import se_create_edge_chamfer, se_create_edge_round, se_identify_active_document
from parametric_sketch import se_create_parametric_rectangle, se_get_sketch_constraints, se_get_sketch_geometry


if __name__ == "__main__":
    register_tool(mcp, se_identify_active_document, read_only=True)
    register_tool(mcp, se_create_edge_round, destructive=True)
    register_tool(mcp, se_create_edge_chamfer, destructive=True)
    register_tool(mcp, se_create_parametric_rectangle)
    register_tool(mcp, se_get_sketch_geometry, read_only=True)
    register_tool(mcp, se_get_sketch_constraints, read_only=True)
    mcp.run()

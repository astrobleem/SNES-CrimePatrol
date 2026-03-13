//@category Analysis

import java.io.File;
import java.io.FileWriter;
import java.io.IOException;
import java.io.PrintWriter;

import ghidra.app.decompiler.DecompInterface;
import ghidra.app.decompiler.DecompileOptions;
import ghidra.app.decompiler.DecompileResults;
import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.Address;
import ghidra.program.model.listing.Function;

public class DecompileFunctionByAddress extends GhidraScript {

	@Override
	protected void run() throws Exception {
		String[] args = getScriptArgs();
		if (args.length < 2) {
			throw new IllegalArgumentException("Expected output directory and at least one address.");
		}

		File outputDir = new File(args[0]);
		if (!outputDir.exists() && !outputDir.mkdirs()) {
			throw new IOException("Could not create output directory: " + outputDir);
		}

		DecompInterface decompiler = new DecompInterface();
		try {
			DecompileOptions options = new DecompileOptions();
			decompiler.setOptions(options);
			decompiler.toggleCCode(true);
			decompiler.toggleSyntaxTree(true);
			decompiler.setSimplificationStyle("decompile");
			if (!decompiler.openProgram(currentProgram)) {
				throw new IOException("Decompiler failed to open program: " + decompiler.getLastMessage());
			}

			for (int i = 1; i < args.length && !monitor.isCancelled(); i++) {
				Address address = toAddr(args[i]);
				Function function = currentProgram.getFunctionManager().getFunctionContaining(address);
				if (function == null) {
					println("No function found for " + args[i]);
					continue;
				}

				File outputFile =
					new File(outputDir, function.getEntryPoint() + "_" + function.getName() + ".c");
				writeDecompilation(decompiler, function, outputFile);
			}
		}
		finally {
			decompiler.dispose();
		}
	}

	private void writeDecompilation(DecompInterface decompiler, Function function, File file)
			throws Exception {
		DecompileResults results = decompiler.decompileFunction(function, 60, monitor);
		try (PrintWriter out = new PrintWriter(new FileWriter(file))) {
			out.println("// function: " + function.getName());
			out.println("// address: " + function.getEntryPoint());
			out.println();
			if (!results.decompileCompleted() || results.getDecompiledFunction() == null) {
				out.println("// decompilation failed: " + results.getErrorMessage());
				return;
			}
			out.println(results.getDecompiledFunction().getC());
		}
	}
}

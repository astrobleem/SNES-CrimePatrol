//@category Analysis

import java.io.File;
import java.io.FileWriter;
import java.io.IOException;
import java.io.PrintWriter;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.TreeMap;

import ghidra.app.decompiler.DecompInterface;
import ghidra.app.decompiler.DecompileOptions;
import ghidra.app.decompiler.DecompileResults;
import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.Address;
import ghidra.program.model.listing.Data;
import ghidra.program.model.listing.DataIterator;
import ghidra.program.model.listing.Function;
import ghidra.program.model.listing.FunctionIterator;
import ghidra.program.model.listing.Instruction;
import ghidra.program.model.listing.Listing;
import ghidra.program.model.listing.Program;
import ghidra.program.model.mem.MemoryBlock;

public class ExportProgramOverview extends GhidraScript {

	@Override
	protected void run() throws Exception {
		String[] args = getScriptArgs();
		if (args.length < 1) {
			throw new IllegalArgumentException("Expected output directory argument.");
		}

		File outputDir = new File(args[0]);
		if (!outputDir.exists() && !outputDir.mkdirs()) {
			throw new IOException("Could not create output directory: " + outputDir);
		}

		writeProgramSummary(new File(outputDir, "program_summary.txt"));
		writeMemoryBlocks(new File(outputDir, "memory_blocks.txt"));
		writeFunctions(new File(outputDir, "functions.tsv"));
		writeImports(new File(outputDir, "imports.tsv"));
		writeImportCallers(new File(outputDir, "import_callers.tsv"));
		writeDefinedStrings(new File(outputDir, "defined_strings.tsv"));
		writeEntryDetails(outputDir);
	}

	private void writeProgramSummary(File file) throws Exception {
		try (PrintWriter out = new PrintWriter(new FileWriter(file))) {
			Program program = currentProgram;
			out.println("name\t" + program.getName());
			out.println("path\t" + program.getExecutablePath());
			out.println("format\t" + program.getExecutableFormat());
			out.println("language\t" + program.getLanguageID());
			out.println("compiler_spec\t" + program.getCompilerSpec().getCompilerSpecID());
			out.println("image_base\t" + program.getImageBase());
			out.println("function_count\t" + program.getFunctionManager().getFunctionCount());
			out.println("external_function_count\t" + countExternalFunctions());

			Map<String, String> metadata = new TreeMap<>(program.getMetadata());
			for (Map.Entry<String, String> entry : metadata.entrySet()) {
				out.println("metadata." + sanitize(entry.getKey()) + "\t" + entry.getValue());
			}

			Function entryFunction = findEntryFunction();
			if (entryFunction != null) {
				out.println("entry_function\t" + entryFunction.getName());
				out.println("entry_address\t" + entryFunction.getEntryPoint());
			}
		}
	}

	private void writeMemoryBlocks(File file) throws Exception {
		try (PrintWriter out = new PrintWriter(new FileWriter(file))) {
			out.println("name\tstart\tend\tsize\tread\twrite\texecute\tinitialized");
			for (MemoryBlock block : currentProgram.getMemory().getBlocks()) {
				out.println(block.getName() + "\t" + block.getStart() + "\t" + block.getEnd() + "\t" +
					block.getSize() + "\t" + block.isRead() + "\t" + block.isWrite() + "\t" +
					block.isExecute() + "\t" + block.isInitialized());
			}
		}
	}

	private void writeFunctions(File file) throws Exception {
		try (PrintWriter out = new PrintWriter(new FileWriter(file))) {
			out.println("entry\tname\tsize\tinstruction_count\tincoming_calls\toutgoing_calls\tthunk");
			FunctionIterator iterator = currentProgram.getFunctionManager().getFunctions(true);
			while (iterator.hasNext() && !monitor.isCancelled()) {
				Function function = iterator.next();
				long instructionCount = countInstructions(function);
				int incoming = safeFunctionCount(function.getCallingFunctions(monitor));
				int outgoing = safeFunctionCount(function.getCalledFunctions(monitor));
				out.println(function.getEntryPoint() + "\t" + function.getName() + "\t" +
					function.getBody().getNumAddresses() + "\t" + instructionCount + "\t" + incoming + "\t" +
					outgoing + "\t" + function.isThunk());
			}
		}
	}

	private void writeImports(File file) throws Exception {
		try (PrintWriter out = new PrintWriter(new FileWriter(file))) {
			out.println("library\tname\tentry\tcalling_functions");

			List<String> lines = new ArrayList<>();
			FunctionIterator iterator = currentProgram.getFunctionManager().getExternalFunctions();
			while (iterator.hasNext() && !monitor.isCancelled()) {
				Function function = iterator.next();
				String library =
					function.getParentNamespace() == null ? "" : function.getParentNamespace().getName();
				int callingCount = safeFunctionCount(function.getCallingFunctions(monitor));
				lines.add(
					library + "\t" + function.getName() + "\t" + function.getEntryPoint() + "\t" + callingCount);
			}
			Collections.sort(lines);
			for (String line : lines) {
				out.println(line);
			}
		}
	}

	private void writeDefinedStrings(File file) throws Exception {
		try (PrintWriter out = new PrintWriter(new FileWriter(file))) {
			out.println("address\ttype\tvalue");
			Listing listing = currentProgram.getListing();
			DataIterator iterator = listing.getDefinedData(true);
			while (iterator.hasNext() && !monitor.isCancelled()) {
				Data data = iterator.next();
				String typeName = data.getDataType().getName().toLowerCase();
				if (!(typeName.contains("string") || typeName.contains("unicode"))) {
					continue;
				}

				String value = data.getDefaultValueRepresentation();
				if (value == null || value.length() < 4) {
					continue;
				}
				out.println(data.getAddress() + "\t" + data.getDataType().getName() + "\t" + clean(value));
			}
		}
	}

	private void writeImportCallers(File file) throws Exception {
		try (PrintWriter out = new PrintWriter(new FileWriter(file))) {
			out.println("library\timport_name\tcaller_entry\tcaller_name");
			FunctionIterator iterator = currentProgram.getFunctionManager().getExternalFunctions();
			while (iterator.hasNext() && !monitor.isCancelled()) {
				Function imported = iterator.next();
				String library =
					imported.getParentNamespace() == null ? "" : imported.getParentNamespace().getName();
				List<Function> callers = new ArrayList<>(imported.getCallingFunctions(monitor));
				Collections.sort(callers, (a, b) -> a.getEntryPoint().compareTo(b.getEntryPoint()));
				for (Function caller : callers) {
					out.println(library + "\t" + imported.getName() + "\t" + caller.getEntryPoint() + "\t" +
						caller.getName());
				}
			}
		}
	}

	private void writeEntryDetails(File outputDir) throws Exception {
		Function entryFunction = findEntryFunction();
		if (entryFunction == null) {
			return;
		}

		try (PrintWriter out = new PrintWriter(new FileWriter(new File(outputDir, "entry_call_tree.txt")))) {
			out.println("function\t" + entryFunction.getName());
			out.println("entry\t" + entryFunction.getEntryPoint());
			out.println();
			out.println("incoming");
			List<Function> incoming = new ArrayList<>(entryFunction.getCallingFunctions(monitor));
			Collections.sort(incoming, (a, b) -> a.getEntryPoint().compareTo(b.getEntryPoint()));
			for (Function function : incoming) {
				out.println(function.getEntryPoint() + "\t" + function.getName());
			}
			out.println();
			out.println("outgoing");
			List<Function> outgoing = new ArrayList<>(entryFunction.getCalledFunctions(monitor));
			Collections.sort(outgoing, (a, b) -> a.getEntryPoint().compareTo(b.getEntryPoint()));
			for (Function function : outgoing) {
				out.println(function.getEntryPoint() + "\t" + function.getName());
			}
		}

		writeDecompilation(entryFunction, new File(outputDir, "entry_decomp.c"));

		List<Function> startupCallees = new ArrayList<>(entryFunction.getCalledFunctions(monitor));
		Collections.sort(startupCallees, (a, b) -> a.getEntryPoint().compareTo(b.getEntryPoint()));
		for (Function function : startupCallees) {
			if (function.isExternal()) {
				continue;
			}
			writeDecompilation(function,
				new File(outputDir, "startup_" + function.getEntryPoint() + "_" + function.getName() + ".c"));
		}
	}

	private void writeDecompilation(Function function, File file) throws Exception {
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
		finally {
			decompiler.dispose();
		}
	}

	private Function findEntryFunction() {
		Map<String, String> metadata = currentProgram.getMetadata();
		String entryPointValue = metadata.get("Address of Entry Point");
		if (entryPointValue != null) {
			try {
				long offset = parseNumber(entryPointValue);
				Address address = currentProgram.getImageBase().add(offset);
				Function function = currentProgram.getFunctionManager().getFunctionContaining(address);
				if (function != null) {
					return function;
				}
			}
			catch (Exception ignored) {
				// Fall through to symbol-based lookup.
			}
		}

		List<Function> candidates = new ArrayList<>();
		FunctionIterator iterator = currentProgram.getFunctionManager().getFunctions(true);
		while (iterator.hasNext()) {
			Function function = iterator.next();
			String name = function.getName().toLowerCase();
			if ("entry".equals(name) || "start".equals(name) || "winmain".equals(name) ||
				"_winmain".equals(name) || "_main".equals(name) || "main".equals(name)) {
				candidates.add(function);
			}
		}
		if (!candidates.isEmpty()) {
			Collections.sort(candidates, (a, b) -> a.getEntryPoint().compareTo(b.getEntryPoint()));
			return candidates.get(0);
		}

		iterator = currentProgram.getFunctionManager().getFunctions(true);
		if (iterator.hasNext()) {
			return iterator.next();
		}
		return null;
	}

	private long countInstructions(Function function) {
		long count = 0;
		Listing listing = currentProgram.getListing();
		for (Instruction instruction : listing.getInstructions(function.getBody(), true)) {
			count++;
		}
		return count;
	}

	private int countExternalFunctions() {
		int count = 0;
		FunctionIterator iterator = currentProgram.getFunctionManager().getExternalFunctions();
		while (iterator.hasNext()) {
			iterator.next();
			count++;
		}
		return count;
	}

	private int safeFunctionCount(Set<Function> functions) {
		return functions == null ? 0 : functions.size();
	}

	private long parseNumber(String value) {
		String trimmed = value.trim();
		if (trimmed.startsWith("0x") || trimmed.startsWith("0X")) {
			return Long.parseLong(trimmed.substring(2), 16);
		}
		if (trimmed.endsWith("h") || trimmed.endsWith("H")) {
			return Long.parseLong(trimmed.substring(0, trimmed.length() - 1), 16);
		}
		return Long.decode(trimmed);
	}

	private String sanitize(String value) {
		return value.replace(' ', '_').replace('\t', '_');
	}

	private String clean(String value) {
		return value.replace("\r", "\\r").replace("\n", "\\n").replace("\t", "\\t");
	}
}

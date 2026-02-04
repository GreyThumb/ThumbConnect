import { useEffect, useState, useCallback } from "react";
import "@/App.css";
import { BrowserRouter, Routes, Route, useNavigate, useSearchParams, Link } from "react-router-dom";
import axios from "axios";
import { Toaster, toast } from "sonner";
import { loadStripe } from "@stripe/stripe-js";
import { Elements, PaymentRequestButtonElement, useStripe, useElements } from "@stripe/react-stripe-js";
import { 
  ShoppingBag, 
  RefreshCw, 
  CheckCircle2, 
  AlertCircle, 
  Package, 
  Layers, 
  Settings2,
  ExternalLink,
  Clock,
  Activity,
  FileWarning,
  LogOut,
  Search,
  ChevronLeft,
  ChevronRight,
  Image as ImageIcon,
  ShoppingCart,
  Minus,
  Plus,
  Trash2,
  Store,
  Copy,
  Lock,
  Truck,
  MapPin,
  CreditCard,
  Wallet,
  Shield,
  ClipboardList,
  ExternalLink as ExternalLinkIcon,
  DollarSign,
  RotateCcw,
  User
} from "lucide-react";

// Shadcn UI Components
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Badge } from "@/components/ui/badge";
import { Progress } from "@/components/ui/progress";
import { Switch } from "@/components/ui/switch";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { ScrollArea } from "@/components/ui/scroll-area";
import { Separator } from "@/components/ui/separator";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
const API = `${BACKEND_URL}/api`;

// ============== CONNECT PAGE ==============
const ConnectPage = () => {
  const [shopDomain, setShopDomain] = useState("");
  const [isConnecting, setIsConnecting] = useState(false);
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();

  useEffect(() => {
    // Check if redirected from OAuth callback
    const connected = searchParams.get("connected");
    const shop = searchParams.get("shop");
    if (connected === "true" && shop) {
      toast.success(`Successfully connected ${shop}!`);
      navigate("/dashboard");
    }
    
    // Check if already connected
    checkConnection();
  }, [searchParams, navigate]);

  const checkConnection = async () => {
    try {
      const response = await axios.get(`${API}/shopify/status`);
      if (response.data.connected) {
        navigate("/dashboard");
      }
    } catch (e) {
      console.error("Error checking connection:", e);
    }
  };

  const handleConnect = async (e) => {
    e.preventDefault();
    if (!shopDomain.trim()) {
      toast.error("Please enter your shop domain");
      return;
    }

    setIsConnecting(true);
    try {
      const response = await axios.post(`${API}/shopify/connect`, {
        shop_domain: shopDomain.trim()
      });
      
      if (response.data.redirect_url) {
        window.location.href = response.data.redirect_url;
      }
    } catch (e) {
      console.error("Connection error:", e);
      toast.error(e.response?.data?.detail || "Failed to initiate connection");
      setIsConnecting(false);
    }
  };

  return (
    <div className="connect-hero min-h-screen flex items-center justify-center p-6">
      <Card className="w-full max-w-md bg-white/95 backdrop-blur-sm shadow-xl border-0">
        <CardHeader className="text-center pb-2">
          <div className="mx-auto mb-4 w-16 h-16 bg-[#008060]/10 rounded-2xl flex items-center justify-center">
            <ShoppingBag className="w-8 h-8 text-[#008060]" />
          </div>
          <CardTitle className="text-2xl font-bold text-[#18181B]">Connect your Store</CardTitle>
          <CardDescription className="text-base mt-2">
            Sync products, inventory, and collections in seconds.
          </CardDescription>
        </CardHeader>
        <CardContent className="pt-4">
          <form onSubmit={handleConnect} className="space-y-4">
            <div className="space-y-2">
              <label htmlFor="shop-domain" className="text-sm font-medium text-[#18181B]">
                Shop Domain
              </label>
              <div className="relative">
                <Input
                  id="shop-domain"
                  data-testid="shop-domain-input"
                  type="text"
                  placeholder="your-store"
                  value={shopDomain}
                  onChange={(e) => setShopDomain(e.target.value)}
                  className="pr-32 h-12 text-base"
                  disabled={isConnecting}
                />
                <span className="absolute right-3 top-1/2 -translate-y-1/2 text-sm text-muted-foreground">
                  .myshopify.com
                </span>
              </div>
            </div>
            
            <Button
              type="submit"
              data-testid="connect-shopify-btn"
              disabled={isConnecting}
              className="w-full h-12 text-lg font-semibold btn-shopify"
            >
              {isConnecting ? (
                <>
                  <RefreshCw className="w-5 h-5 mr-2 animate-spin" />
                  Connecting...
                </>
              ) : (
                <>
                  <ShoppingBag className="w-5 h-5 mr-2" />
                  Connect Shopify
                </>
              )}
            </Button>
          </form>

          <div className="mt-6 pt-6 border-t border-border">
            <div className="flex items-center gap-2 text-sm text-muted-foreground">
              <CheckCircle2 className="w-4 h-4 text-[#008060]" />
              <span>Secure OAuth 2.0 Connection</span>
            </div>
            <div className="flex items-center gap-2 text-sm text-muted-foreground mt-2">
              <CheckCircle2 className="w-4 h-4 text-[#008060]" />
              <span>Read-only access available</span>
            </div>
          </div>
        </CardContent>
      </Card>
    </div>
  );
};

// ============== DASHBOARD PAGE ==============
const Dashboard = () => {
  const [status, setStatus] = useState(null);
  const [shops, setShops] = useState([]);
  const [activeShopId, setActiveShopId] = useState(null);
  const [products, setProducts] = useState([]);
  const [collections, setCollections] = useState([]);
  const [syncJobs, setSyncJobs] = useState([]);
  const [errorLogs, setErrorLogs] = useState([]);
  const [activity, setActivity] = useState([]);
  const [orders, setOrders] = useState([]);
  const [ordersPage, setOrdersPage] = useState(1);
  const [ordersTotalPages, setOrdersTotalPages] = useState(1);
  const [ordersTotal, setOrdersTotal] = useState(0);
  const [selectedOrder, setSelectedOrder] = useState(null);
  const [isLoading, setIsLoading] = useState(true);
  const [isSyncing, setIsSyncing] = useState(false);
  const [currentPage, setCurrentPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);
  const [searchQuery, setSearchQuery] = useState("");
  const [disconnectDialog, setDisconnectDialog] = useState(false);
  const [selectedProduct, setSelectedProduct] = useState(null);
  const navigate = useNavigate();

  const fetchStatus = useCallback(async () => {
    try {
      const response = await axios.get(`${API}/shopify/status`);
      setStatus(response.data);
      return response.data;
    } catch (e) {
      console.error("Error fetching status:", e);
      return null;
    }
  }, []);

  const fetchShops = useCallback(async () => {
    try {
      const response = await axios.get(`${API}/shopify/shops`);
      setShops(response.data.shops || []);
      if (response.data.shops?.length > 0 && !activeShopId) {
        setActiveShopId(response.data.shops[0].id);
      }
    } catch (e) {
      console.error("Error fetching shops:", e);
    }
  }, [activeShopId]);

  const fetchProducts = useCallback(async (page = 1, search = "") => {
    if (!activeShopId) return;
    try {
      const params = new URLSearchParams({ shop_id: activeShopId, page, limit: 20 });
      if (search) params.append("search", search);
      const response = await axios.get(`${API}/shopify/products?${params}`);
      setProducts(response.data.products || []);
      setTotalPages(response.data.pages || 1);
      setCurrentPage(response.data.page || 1);
    } catch (e) {
      console.error("Error fetching products:", e);
    }
  }, [activeShopId]);

  const fetchCollections = useCallback(async () => {
    if (!activeShopId) return;
    try {
      const response = await axios.get(`${API}/shopify/collections?shop_id=${activeShopId}`);
      setCollections(response.data.collections || []);
    } catch (e) {
      console.error("Error fetching collections:", e);
    }
  }, [activeShopId]);

  const fetchSyncJobs = useCallback(async () => {
    if (!activeShopId) return;
    try {
      const response = await axios.get(`${API}/shopify/jobs?shop_id=${activeShopId}&limit=5`);
      setSyncJobs(response.data.jobs || []);
    } catch (e) {
      console.error("Error fetching sync jobs:", e);
    }
  }, [activeShopId]);

  const fetchErrorLogs = useCallback(async () => {
    if (!activeShopId) return;
    try {
      const response = await axios.get(`${API}/shopify/logs?shop_id=${activeShopId}&limit=20`);
      setErrorLogs(response.data.logs || []);
    } catch (e) {
      console.error("Error fetching error logs:", e);
    }
  }, [activeShopId]);

  const fetchActivity = useCallback(async () => {
    if (!activeShopId) return;
    try {
      const response = await axios.get(`${API}/shopify/activity?shop_id=${activeShopId}&limit=10`);
      setActivity(response.data.events || []);
    } catch (e) {
      console.error("Error fetching activity:", e);
    }
  }, [activeShopId]);

  const fetchOrders = useCallback(async (page = 1) => {
    if (!activeShopId) return;
    try {
      const response = await axios.get(`${API}/orders/shop/${activeShopId}?page=${page}&limit=20`);
      setOrders(response.data.orders || []);
      setOrdersTotal(response.data.total || 0);
      setOrdersTotalPages(response.data.pages || 1);
      setOrdersPage(response.data.page || 1);
    } catch (e) {
      console.error("Error fetching orders:", e);
    }
  }, [activeShopId]);

  const loadAllData = useCallback(async () => {
    setIsLoading(true);
    const statusData = await fetchStatus();
    if (!statusData?.connected) {
      navigate("/");
      return;
    }
    await fetchShops();
    setIsLoading(false);
  }, [fetchStatus, fetchShops, navigate]);

  useEffect(() => {
    loadAllData();
  }, [loadAllData]);

  useEffect(() => {
    if (activeShopId) {
      fetchProducts(1, searchQuery);
      fetchCollections();
      fetchSyncJobs();
      fetchErrorLogs();
      fetchActivity();
      fetchOrders(1);
    }
  }, [activeShopId, fetchProducts, fetchCollections, fetchSyncJobs, fetchErrorLogs, fetchActivity, fetchOrders, searchQuery]);

  // Poll for sync job updates
  useEffect(() => {
    if (!isSyncing) return;
    const interval = setInterval(() => {
      fetchSyncJobs();
      fetchProducts(currentPage, searchQuery);
      fetchStatus();
    }, 3000);
    return () => clearInterval(interval);
  }, [isSyncing, fetchSyncJobs, fetchProducts, fetchStatus, currentPage, searchQuery]);

  const handleSync = async () => {
    if (!activeShopId) return;
    setIsSyncing(true);
    try {
      await axios.post(`${API}/shopify/import`, { shop_id: activeShopId });
      toast.success("Import started! This may take a few minutes.");
      fetchSyncJobs();
    } catch (e) {
      console.error("Sync error:", e);
      toast.error(e.response?.data?.detail || "Failed to start sync");
      setIsSyncing(false);
    }
  };

  const handleDisconnect = async () => {
    if (!activeShopId) return;
    try {
      await axios.post(`${API}/shopify/disconnect?shop_id=${activeShopId}`);
      toast.success("Store disconnected");
      navigate("/");
    } catch (e) {
      console.error("Disconnect error:", e);
      toast.error("Failed to disconnect store");
    }
    setDisconnectDialog(false);
  };

  const toggleCollectionSync = async (collectionId) => {
    try {
      await axios.post(`${API}/shopify/collections/${collectionId}/toggle-sync?shop_id=${activeShopId}`);
      fetchCollections();
    } catch (e) {
      console.error("Toggle error:", e);
      toast.error("Failed to update collection");
    }
  };

  const formatDate = (dateStr) => {
    if (!dateStr) return "Never";
    const date = new Date(dateStr);
    return date.toLocaleString();
  };

  const getStatusBadge = (jobStatus) => {
    const styles = {
      completed: "bg-[#008060]/10 text-[#008060] border-[#008060]/20",
      in_progress: "bg-blue-50 text-blue-600 border-blue-200",
      pending: "bg-yellow-50 text-yellow-600 border-yellow-200",
      failed: "bg-red-50 text-red-600 border-red-200"
    };
    return styles[jobStatus] || styles.pending;
  };

  // Check if any job is in progress
  useEffect(() => {
    const hasInProgress = syncJobs.some(j => j.status === "in_progress");
    setIsSyncing(hasInProgress);
  }, [syncJobs]);

  if (isLoading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-white">
        <RefreshCw className="w-8 h-8 animate-spin text-[#008060]" />
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-[#F8F9FA]">
      {/* Header */}
      <header className="bg-white border-b border-border sticky top-0 z-50">
        <div className="max-w-7xl mx-auto px-6 py-4 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 bg-[#008060]/10 rounded-lg flex items-center justify-center">
              <ShoppingBag className="w-5 h-5 text-[#008060]" />
            </div>
            <div>
              <h1 className="text-xl font-bold text-[#18181B]">Thumb</h1>
              <p className="text-sm text-muted-foreground">Shopify Integration</p>
            </div>
          </div>
          {status?.shop_domain && (
            <div className="flex items-center gap-4">
              <div className="status-connected px-3 py-1.5 rounded-full flex items-center gap-2">
                <span className="w-2 h-2 bg-[#008060] rounded-full"></span>
                <span className="text-sm font-medium">{status.shop_domain}</span>
              </div>
              <Button
                variant="ghost"
                size="sm"
                onClick={() => setDisconnectDialog(true)}
                className="text-muted-foreground hover:text-red-600"
                data-testid="disconnect-btn"
              >
                <LogOut className="w-4 h-4" />
              </Button>
            </div>
          )}
        </div>
      </header>

      {/* Main Content */}
      <main className="max-w-7xl mx-auto px-6 py-8">
        {/* Status Hero Card */}
        <Card className="mb-6 border-0 shadow-sm" data-testid="status-hero-card">
          <CardContent className="p-6">
            <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
              <div className="flex items-center gap-4">
                <div className="w-14 h-14 bg-[#008060]/10 rounded-xl flex items-center justify-center">
                  <CheckCircle2 className="w-7 h-7 text-[#008060]" />
                </div>
                <div>
                  <h2 className="text-lg font-semibold text-[#18181B]">Store Connected</h2>
                  <div className="flex items-center gap-4 mt-1 text-sm text-muted-foreground">
                    <span className="flex items-center gap-1">
                      <Clock className="w-4 h-4" />
                      Last sync: {formatDate(status?.last_sync_at)}
                    </span>
                  </div>
                </div>
              </div>
              <Button
                onClick={handleSync}
                disabled={isSyncing}
                className="btn-shopify h-11 px-6"
                data-testid="sync-now-btn"
              >
                {isSyncing ? (
                  <>
                    <RefreshCw className="w-4 h-4 mr-2 animate-spin" />
                    Syncing...
                  </>
                ) : (
                  <>
                    <RefreshCw className="w-4 h-4 mr-2" />
                    Sync Now
                  </>
                )}
              </Button>
            </div>
            
            {/* Sync Progress */}
            {isSyncing && syncJobs[0]?.status === "in_progress" && (
              <div className="mt-6 animate-fade-in">
                <div className="flex items-center justify-between text-sm mb-2">
                  <span className="text-muted-foreground">Import Progress</span>
                  <span className="font-medium">{syncJobs[0]?.processed_items || 0} products</span>
                </div>
                <Progress value={100} className="h-2 progress-animated bg-[#008060]" />
              </div>
            )}
          </CardContent>
        </Card>

        {/* Stats Grid */}
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4 mb-6">
          <Card className="border-0 shadow-sm card-hover" data-testid="stat-products">
            <CardContent className="p-6">
              <div className="flex items-center justify-between">
                <Package className="w-5 h-5 text-muted-foreground" />
              </div>
              <p className="stat-value mt-3 text-[#18181B]">{status?.stats?.products || 0}</p>
              <p className="text-sm text-muted-foreground mt-1">Products</p>
            </CardContent>
          </Card>
          <Card className="border-0 shadow-sm card-hover" data-testid="stat-variants">
            <CardContent className="p-6">
              <div className="flex items-center justify-between">
                <Layers className="w-5 h-5 text-muted-foreground" />
              </div>
              <p className="stat-value mt-3 text-[#18181B]">{status?.stats?.variants || 0}</p>
              <p className="text-sm text-muted-foreground mt-1">Variants</p>
            </CardContent>
          </Card>
          <Card className="border-0 shadow-sm card-hover" data-testid="stat-images">
            <CardContent className="p-6">
              <div className="flex items-center justify-between">
                <ImageIcon className="w-5 h-5 text-muted-foreground" />
              </div>
              <p className="stat-value mt-3 text-[#18181B]">{status?.stats?.images || 0}</p>
              <p className="text-sm text-muted-foreground mt-1">Images</p>
            </CardContent>
          </Card>
          <Card className="border-0 shadow-sm card-hover" data-testid="stat-collections">
            <CardContent className="p-6">
              <div className="flex items-center justify-between">
                <Settings2 className="w-5 h-5 text-muted-foreground" />
              </div>
              <p className="stat-value mt-3 text-[#18181B]">{status?.stats?.collections || 0}</p>
              <p className="text-sm text-muted-foreground mt-1">Collections</p>
            </CardContent>
          </Card>
        </div>

        {/* Tabs */}
        <Tabs defaultValue="products" className="space-y-6">
          <TabsList className="bg-white border border-border p-1 h-auto">
            <TabsTrigger value="products" className="px-4 py-2" data-testid="tab-products">
              <Package className="w-4 h-4 mr-2" />
              Products
            </TabsTrigger>
            <TabsTrigger value="orders" className="px-4 py-2" data-testid="tab-orders">
              <ClipboardList className="w-4 h-4 mr-2" />
              Orders
            </TabsTrigger>
            <TabsTrigger value="collections" className="px-4 py-2" data-testid="tab-collections">
              <Layers className="w-4 h-4 mr-2" />
              Collections
            </TabsTrigger>
            <TabsTrigger value="activity" className="px-4 py-2" data-testid="tab-activity">
              <Activity className="w-4 h-4 mr-2" />
              Activity
            </TabsTrigger>
            <TabsTrigger value="logs" className="px-4 py-2" data-testid="tab-logs">
              <FileWarning className="w-4 h-4 mr-2" />
              Logs
            </TabsTrigger>
          </TabsList>

          {/* Products Tab */}
          <TabsContent value="products" className="space-y-4">
            <Card className="border-0 shadow-sm">
              <CardHeader className="pb-4">
                <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
                  <div>
                    <CardTitle className="text-lg">Imported Products</CardTitle>
                    <CardDescription>Products synced from your Shopify store</CardDescription>
                  </div>
                  <div className="relative w-full md:w-64">
                    <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-muted-foreground" />
                    <Input
                      placeholder="Search products..."
                      value={searchQuery}
                      onChange={(e) => {
                        setSearchQuery(e.target.value);
                        setCurrentPage(1);
                      }}
                      className="pl-9"
                      data-testid="search-products-input"
                    />
                  </div>
                </div>
              </CardHeader>
              <CardContent>
                <ScrollArea className="h-[400px]">
                  <Table>
                    <TableHeader>
                      <TableRow>
                        <TableHead>Product</TableHead>
                        <TableHead>Vendor</TableHead>
                        <TableHead>Type</TableHead>
                        <TableHead className="text-right">Variants</TableHead>
                        <TableHead className="text-right">Inventory</TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {products.length === 0 ? (
                        <TableRow>
                          <TableCell colSpan={5} className="text-center py-8 text-muted-foreground">
                            {searchQuery ? "No products match your search" : "No products imported yet. Click 'Sync Now' to start."}
                          </TableCell>
                        </TableRow>
                      ) : (
                        products.map((product) => (
                          <TableRow 
                            key={product.id} 
                            className="cursor-pointer table-row-hover"
                            onClick={() => setSelectedProduct(product)}
                            data-testid={`product-row-${product.shopify_id}`}
                          >
                            <TableCell>
                              <div className="flex items-center gap-3">
                                {product.images?.[0]?.src ? (
                                  <img 
                                    src={product.images[0].src} 
                                    alt={product.title}
                                    className="w-10 h-10 object-cover rounded-md border"
                                  />
                                ) : (
                                  <div className="w-10 h-10 bg-muted rounded-md flex items-center justify-center">
                                    <Package className="w-5 h-5 text-muted-foreground" />
                                  </div>
                                )}
                                <div>
                                  <p className="font-medium text-[#18181B] line-clamp-1">{product.title}</p>
                                  <p className="text-xs text-muted-foreground mono-text">{product.shopify_id}</p>
                                </div>
                              </div>
                            </TableCell>
                            <TableCell className="text-muted-foreground">{product.vendor || "—"}</TableCell>
                            <TableCell className="text-muted-foreground">{product.product_type || "—"}</TableCell>
                            <TableCell className="text-right">{product.variants?.length || 0}</TableCell>
                            <TableCell className="text-right">
                              {product.variants?.reduce((sum, v) => sum + (v.inventory_quantity || 0), 0)}
                            </TableCell>
                          </TableRow>
                        ))
                      )}
                    </TableBody>
                  </Table>
                </ScrollArea>
                
                {/* Pagination */}
                {totalPages > 1 && (
                  <div className="flex items-center justify-between mt-4 pt-4 border-t">
                    <p className="text-sm text-muted-foreground">
                      Page {currentPage} of {totalPages}
                    </p>
                    <div className="flex items-center gap-2">
                      <Button
                        variant="outline"
                        size="sm"
                        onClick={() => {
                          const newPage = currentPage - 1;
                          setCurrentPage(newPage);
                          fetchProducts(newPage, searchQuery);
                        }}
                        disabled={currentPage === 1}
                        data-testid="prev-page-btn"
                      >
                        <ChevronLeft className="w-4 h-4" />
                      </Button>
                      <Button
                        variant="outline"
                        size="sm"
                        onClick={() => {
                          const newPage = currentPage + 1;
                          setCurrentPage(newPage);
                          fetchProducts(newPage, searchQuery);
                        }}
                        disabled={currentPage === totalPages}
                        data-testid="next-page-btn"
                      >
                        <ChevronRight className="w-4 h-4" />
                      </Button>
                    </div>
                  </div>
                )}
              </CardContent>
            </Card>
          </TabsContent>

          {/* Orders Tab */}
          <TabsContent value="orders" className="space-y-4">
            <Card className="border-0 shadow-sm">
              <CardHeader className="pb-4">
                <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
                  <div>
                    <CardTitle className="text-lg">Store Orders</CardTitle>
                    <CardDescription>Orders placed through Thumb for your store</CardDescription>
                  </div>
                  <Badge variant="outline" className="w-fit">
                    {ordersTotal} total orders
                  </Badge>
                </div>
              </CardHeader>
              <CardContent>
                <ScrollArea className="h-[400px]">
                  <Table>
                    <TableHeader>
                      <TableRow>
                        <TableHead>Order ID</TableHead>
                        <TableHead>Customer</TableHead>
                        <TableHead className="text-right">Items</TableHead>
                        <TableHead className="text-right">Shipping</TableHead>
                        <TableHead className="text-right">Total</TableHead>
                        <TableHead>Status</TableHead>
                        <TableHead>Shopify</TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {orders.length === 0 ? (
                        <TableRow>
                          <TableCell colSpan={7} className="text-center py-8 text-muted-foreground">
                            No orders yet. Orders will appear here once customers purchase from your store.
                          </TableCell>
                        </TableRow>
                      ) : (
                        orders.map((order) => (
                          <TableRow 
                            key={order.id}
                            className="cursor-pointer table-row-hover"
                            onClick={() => setSelectedOrder(order)}
                            data-testid={`order-row-${order.id}`}
                          >
                            <TableCell>
                              <div>
                                <p className="font-medium text-[#18181B] mono-text text-xs">
                                  {order.id.substring(0, 12)}...
                                </p>
                                {order.shopify_order_name && (
                                  <p className="text-xs text-muted-foreground">{order.shopify_order_name}</p>
                                )}
                              </div>
                            </TableCell>
                            <TableCell>
                              <div className="flex items-center gap-2">
                                <User className="w-4 h-4 text-muted-foreground" />
                                <div>
                                  <p className="text-sm font-medium">{order.customer_name || "—"}</p>
                                  <p className="text-xs text-muted-foreground truncate max-w-[150px]">
                                    {order.customer_email}
                                  </p>
                                </div>
                              </div>
                            </TableCell>
                            <TableCell className="text-right">{order.item_count}</TableCell>
                            <TableCell className="text-right">${order.shipping_amount}</TableCell>
                            <TableCell className="text-right font-semibold">${order.order_total}</TableCell>
                            <TableCell>
                              <Badge 
                                variant="outline" 
                                className={
                                  order.status === "created" || order.status === "fulfilled" || order.status === "shipped" 
                                    ? "bg-[#008060]/10 text-[#008060] border-[#008060]/20" 
                                    : order.status === "refunded" || order.status === "partially_refunded"
                                    ? "bg-orange-50 text-orange-600 border-orange-200"
                                    : order.status === "failed" || order.status === "cancelled"
                                    ? "bg-red-50 text-red-600 border-red-200"
                                    : "bg-yellow-50 text-yellow-600 border-yellow-200"
                                }
                              >
                                {order.status === "partially_refunded" ? "partial refund" : order.status}
                              </Badge>
                            </TableCell>
                            <TableCell>
                              {order.shopify_order_id ? (
                                <a
                                  href={`https://${order.shop_domain}/admin/orders/${order.shopify_order_id}`}
                                  target="_blank"
                                  rel="noopener noreferrer"
                                  onClick={(e) => e.stopPropagation()}
                                  className="text-[#008060] hover:underline flex items-center gap-1"
                                  data-testid={`order-shopify-link-${order.id}`}
                                >
                                  <ExternalLinkIcon className="w-3 h-3" />
                                  View
                                </a>
                              ) : (
                                <span className="text-muted-foreground text-xs">—</span>
                              )}
                            </TableCell>
                          </TableRow>
                        ))
                      )}
                    </TableBody>
                  </Table>
                </ScrollArea>

                {/* Pagination */}
                {ordersTotalPages > 1 && (
                  <div className="flex items-center justify-between mt-4 pt-4 border-t">
                    <p className="text-sm text-muted-foreground">
                      Page {ordersPage} of {ordersTotalPages}
                    </p>
                    <div className="flex items-center gap-2">
                      <Button
                        variant="outline"
                        size="sm"
                        onClick={() => {
                          const newPage = ordersPage - 1;
                          setOrdersPage(newPage);
                          fetchOrders(newPage);
                        }}
                        disabled={ordersPage === 1}
                        data-testid="orders-prev-page-btn"
                      >
                        <ChevronLeft className="w-4 h-4" />
                      </Button>
                      <Button
                        variant="outline"
                        size="sm"
                        onClick={() => {
                          const newPage = ordersPage + 1;
                          setOrdersPage(newPage);
                          fetchOrders(newPage);
                        }}
                        disabled={ordersPage === ordersTotalPages}
                        data-testid="orders-next-page-btn"
                      >
                        <ChevronRight className="w-4 h-4" />
                      </Button>
                    </div>
                  </div>
                )}
              </CardContent>
            </Card>
          </TabsContent>

          {/* Collections Tab */}
          <TabsContent value="collections" className="space-y-4">
            <Card className="border-0 shadow-sm">
              <CardHeader>
                <CardTitle className="text-lg">Collections</CardTitle>
                <CardDescription>Toggle collections to include in sync</CardDescription>
              </CardHeader>
              <CardContent>
                <ScrollArea className="h-[400px]">
                  {collections.length === 0 ? (
                    <p className="text-center py-8 text-muted-foreground">
                      No collections imported yet.
                    </p>
                  ) : (
                    <div className="space-y-3">
                      {collections.map((collection) => (
                        <div 
                          key={collection.id}
                          className="flex items-center justify-between p-4 border rounded-lg hover:bg-muted/50 transition-colors"
                          data-testid={`collection-${collection.shopify_id}`}
                        >
                          <div className="flex items-center gap-3">
                            {collection.image_url ? (
                              <img 
                                src={collection.image_url} 
                                alt={collection.title}
                                className="w-12 h-12 object-cover rounded-md border"
                              />
                            ) : (
                              <div className="w-12 h-12 bg-muted rounded-md flex items-center justify-center">
                                <Layers className="w-6 h-6 text-muted-foreground" />
                              </div>
                            )}
                            <div>
                              <p className="font-medium text-[#18181B]">{collection.title}</p>
                              <p className="text-sm text-muted-foreground">
                                {collection.products_count || 0} products
                              </p>
                            </div>
                          </div>
                          <Switch
                            checked={collection.is_synced}
                            onCheckedChange={() => toggleCollectionSync(collection.shopify_id)}
                            data-testid={`collection-sync-toggle-${collection.shopify_id}`}
                          />
                        </div>
                      ))}
                    </div>
                  )}
                </ScrollArea>
              </CardContent>
            </Card>
          </TabsContent>

          {/* Activity Tab */}
          <TabsContent value="activity" className="space-y-4">
            <Card className="border-0 shadow-sm">
              <CardHeader>
                <CardTitle className="text-lg">Recent Activity</CardTitle>
                <CardDescription>Webhook events and sync jobs</CardDescription>
              </CardHeader>
              <CardContent>
                <ScrollArea className="h-[400px]">
                  {/* Sync Jobs */}
                  {syncJobs.length > 0 && (
                    <div className="mb-6">
                      <h4 className="text-sm font-medium text-muted-foreground mb-3">Sync Jobs</h4>
                      <div className="space-y-2">
                        {syncJobs.map((job) => (
                          <div 
                            key={job.id}
                            className="flex items-center justify-between p-3 border rounded-lg"
                            data-testid={`sync-job-${job.id}`}
                          >
                            <div className="flex items-center gap-3">
                              {job.status === "in_progress" ? (
                                <RefreshCw className="w-4 h-4 text-blue-600 animate-spin" />
                              ) : job.status === "completed" ? (
                                <CheckCircle2 className="w-4 h-4 text-[#008060]" />
                              ) : job.status === "failed" ? (
                                <AlertCircle className="w-4 h-4 text-red-500" />
                              ) : (
                                <Clock className="w-4 h-4 text-yellow-500" />
                              )}
                              <div>
                                <p className="font-medium text-sm">{job.job_type}</p>
                                <p className="text-xs text-muted-foreground">
                                  {job.processed_items} items • {formatDate(job.created_at)}
                                </p>
                              </div>
                            </div>
                            <Badge variant="outline" className={getStatusBadge(job.status)}>
                              {job.status}
                            </Badge>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}

                  <Separator className="my-4" />

                  {/* Webhook Events */}
                  <div>
                    <h4 className="text-sm font-medium text-muted-foreground mb-3">Webhook Events</h4>
                    {activity.length === 0 ? (
                      <p className="text-center py-4 text-muted-foreground text-sm">
                        No webhook events yet.
                      </p>
                    ) : (
                      <div className="space-y-2">
                        {activity.map((event) => (
                          <div 
                            key={event.id}
                            className="flex items-center justify-between p-3 border rounded-lg"
                            data-testid={`webhook-event-${event.id}`}
                          >
                            <div className="flex items-center gap-3">
                              <Activity className="w-4 h-4 text-muted-foreground" />
                              <div>
                                <p className="font-medium text-sm mono-text">{event.topic}</p>
                                <p className="text-xs text-muted-foreground">
                                  ID: {event.shopify_id} • {formatDate(event.created_at)}
                                </p>
                              </div>
                            </div>
                            <Badge variant="outline" className={event.processed ? "bg-[#008060]/10 text-[#008060]" : "bg-yellow-50 text-yellow-600"}>
                              {event.processed ? "Processed" : "Pending"}
                            </Badge>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                </ScrollArea>
              </CardContent>
            </Card>
          </TabsContent>

          {/* Logs Tab */}
          <TabsContent value="logs" className="space-y-4">
            <Card className="border-0 shadow-sm">
              <CardHeader>
                <CardTitle className="text-lg">Error Logs</CardTitle>
                <CardDescription>Recent errors and issues</CardDescription>
              </CardHeader>
              <CardContent>
                <ScrollArea className="h-[400px]">
                  {errorLogs.length === 0 ? (
                    <div className="text-center py-8">
                      <CheckCircle2 className="w-12 h-12 text-[#008060] mx-auto mb-3" />
                      <p className="text-muted-foreground">No errors to display</p>
                    </div>
                  ) : (
                    <div className="space-y-2">
                      {errorLogs.map((log) => (
                        <div 
                          key={log.id}
                          className="p-4 border border-red-200 bg-red-50/50 rounded-lg"
                          data-testid={`error-log-${log.id}`}
                        >
                          <div className="flex items-start gap-3">
                            <AlertCircle className="w-4 h-4 text-red-500 mt-0.5" />
                            <div className="flex-1 min-w-0">
                              <p className="font-medium text-sm text-red-700">{log.error_type}</p>
                              <p className="text-sm text-red-600 mt-1 break-words">{log.message}</p>
                              <p className="text-xs text-red-400 mt-2">{formatDate(log.created_at)}</p>
                            </div>
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </ScrollArea>
              </CardContent>
            </Card>
          </TabsContent>
        </Tabs>
      </main>

      {/* Product Detail Dialog */}
      <Dialog open={!!selectedProduct} onOpenChange={() => setSelectedProduct(null)}>
        <DialogContent className="max-w-2xl max-h-[80vh] overflow-y-auto">
          <DialogHeader>
            <DialogTitle>{selectedProduct?.title}</DialogTitle>
            <DialogDescription className="mono-text">
              Shopify ID: {selectedProduct?.shopify_id}
            </DialogDescription>
          </DialogHeader>
          {selectedProduct && (
            <div className="space-y-6 mt-4">
              {/* Images */}
              {selectedProduct.images?.length > 0 && (
                <div className="flex gap-2 overflow-x-auto pb-2">
                  {selectedProduct.images.map((img, idx) => (
                    <img 
                      key={idx}
                      src={img.src} 
                      alt={img.alt || selectedProduct.title}
                      className="w-24 h-24 object-cover rounded-md border flex-shrink-0"
                    />
                  ))}
                </div>
              )}

              {/* Details */}
              <div className="grid grid-cols-2 gap-4 text-sm">
                <div>
                  <p className="text-muted-foreground">Vendor</p>
                  <p className="font-medium">{selectedProduct.vendor || "—"}</p>
                </div>
                <div>
                  <p className="text-muted-foreground">Product Type</p>
                  <p className="font-medium">{selectedProduct.product_type || "—"}</p>
                </div>
                <div>
                  <p className="text-muted-foreground">Status</p>
                  <Badge variant="outline" className={selectedProduct.status === "active" ? "bg-[#008060]/10 text-[#008060]" : ""}>
                    {selectedProduct.status}
                  </Badge>
                </div>
                <div>
                  <p className="text-muted-foreground">Handle</p>
                  <p className="font-medium mono-text">{selectedProduct.handle}</p>
                </div>
              </div>

              {/* Tags */}
              {selectedProduct.tags?.length > 0 && (
                <div>
                  <p className="text-sm text-muted-foreground mb-2">Tags</p>
                  <div className="flex flex-wrap gap-2">
                    {selectedProduct.tags.map((tag, idx) => (
                      <Badge key={idx} variant="secondary">{tag}</Badge>
                    ))}
                  </div>
                </div>
              )}

              {/* Variants */}
              {selectedProduct.variants?.length > 0 && (
                <div>
                  <p className="text-sm text-muted-foreground mb-2">Variants ({selectedProduct.variants.length})</p>
                  <div className="border rounded-lg overflow-hidden">
                    <Table>
                      <TableHeader>
                        <TableRow>
                          <TableHead>Title</TableHead>
                          <TableHead>SKU</TableHead>
                          <TableHead className="text-right">Price</TableHead>
                          <TableHead className="text-right">Inventory</TableHead>
                        </TableRow>
                      </TableHeader>
                      <TableBody>
                        {selectedProduct.variants.map((variant, idx) => (
                          <TableRow key={idx}>
                            <TableCell className="font-medium">{variant.title}</TableCell>
                            <TableCell className="mono-text text-muted-foreground">{variant.sku || "—"}</TableCell>
                            <TableCell className="text-right">${variant.price}</TableCell>
                            <TableCell className="text-right">{variant.inventory_quantity}</TableCell>
                          </TableRow>
                        ))}
                      </TableBody>
                    </Table>
                  </div>
                </div>
              )}

              {/* Reviews */}
              {selectedProduct.average_rating && (
                <div className="flex items-center gap-4 p-4 bg-muted rounded-lg">
                  <div>
                    <p className="text-sm text-muted-foreground">Average Rating</p>
                    <p className="text-2xl font-bold">{selectedProduct.average_rating.toFixed(1)} ⭐</p>
                  </div>
                  <div>
                    <p className="text-sm text-muted-foreground">Reviews</p>
                    <p className="text-2xl font-bold">{selectedProduct.review_count}</p>
                  </div>
                  {selectedProduct.reviews_source && (
                    <Badge variant="outline" className="ml-auto">{selectedProduct.reviews_source}</Badge>
                  )}
                </div>
              )}
            </div>
          )}
        </DialogContent>
      </Dialog>

      {/* Order Detail Dialog */}
      <Dialog open={!!selectedOrder} onOpenChange={() => setSelectedOrder(null)}>
        <DialogContent className="max-w-2xl max-h-[80vh] overflow-y-auto">
          <DialogHeader>
            <DialogTitle className="flex items-center gap-2">
              <ClipboardList className="w-5 h-5" />
              Order Details
            </DialogTitle>
            <DialogDescription className="mono-text">
              Thumb Order: {selectedOrder?.id}
            </DialogDescription>
          </DialogHeader>
          {selectedOrder && (
            <div className="space-y-6 mt-4">
              {/* Order Status Header */}
              <div className="flex items-center justify-between p-4 bg-muted rounded-lg">
                <div>
                  <p className="text-sm text-muted-foreground">Status</p>
                  <Badge 
                    variant="outline" 
                    className={
                      selectedOrder.status === "created" || selectedOrder.status === "fulfilled" || selectedOrder.status === "shipped" 
                        ? "bg-[#008060]/10 text-[#008060] border-[#008060]/20 mt-1" 
                        : selectedOrder.status === "refunded" || selectedOrder.status === "partially_refunded"
                        ? "bg-orange-50 text-orange-600 border-orange-200 mt-1"
                        : selectedOrder.status === "failed" || selectedOrder.status === "cancelled"
                        ? "bg-red-50 text-red-600 border-red-200 mt-1"
                        : "bg-yellow-50 text-yellow-600 border-yellow-200 mt-1"
                    }
                  >
                    {selectedOrder.status}
                  </Badge>
                </div>
                {selectedOrder.shopify_order_id && (
                  <a
                    href={`https://${selectedOrder.shop_domain}/admin/orders/${selectedOrder.shopify_order_id}`}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="flex items-center gap-2 text-[#008060] hover:underline"
                  >
                    <ExternalLinkIcon className="w-4 h-4" />
                    View in Shopify
                  </a>
                )}
              </div>

              {/* Order Info Grid */}
              <div className="grid grid-cols-2 gap-4 text-sm">
                <div>
                  <p className="text-muted-foreground">Shopify Order</p>
                  <p className="font-medium">{selectedOrder.shopify_order_name || selectedOrder.shopify_order_id || "—"}</p>
                </div>
                <div>
                  <p className="text-muted-foreground">Fulfillment</p>
                  <Badge variant="outline" className={
                    selectedOrder.fulfillment_status === "fulfilled" 
                      ? "bg-[#008060]/10 text-[#008060]" 
                      : selectedOrder.fulfillment_status === "partial"
                      ? "bg-yellow-50 text-yellow-600"
                      : ""
                  }>
                    {selectedOrder.fulfillment_status || "unfulfilled"}
                  </Badge>
                </div>
                <div>
                  <p className="text-muted-foreground">Created</p>
                  <p className="font-medium">{new Date(selectedOrder.created_at).toLocaleString()}</p>
                </div>
                <div>
                  <p className="text-muted-foreground">Payment ID</p>
                  <p className="font-medium mono-text text-xs">{selectedOrder.payment_id?.substring(0, 16)}...</p>
                </div>
              </div>

              <Separator />

              {/* Customer Info */}
              <div>
                <h4 className="font-medium mb-3 flex items-center gap-2">
                  <User className="w-4 h-4" />
                  Customer
                </h4>
                <div className="bg-muted/50 rounded-lg p-4 space-y-2">
                  <p className="font-medium">{selectedOrder.customer_name || "—"}</p>
                  <p className="text-sm text-muted-foreground">{selectedOrder.customer_email}</p>
                  {selectedOrder.customer_phone && (
                    <p className="text-sm text-muted-foreground">{selectedOrder.customer_phone}</p>
                  )}
                </div>
              </div>

              {/* Shipping Address */}
              {selectedOrder.shipping_address && Object.keys(selectedOrder.shipping_address).length > 0 && (
                <div>
                  <h4 className="font-medium mb-3 flex items-center gap-2">
                    <Truck className="w-4 h-4" />
                    Shipping
                  </h4>
                  <div className="bg-muted/50 rounded-lg p-4">
                    <p className="text-sm">
                      {selectedOrder.shipping_address.street && `${selectedOrder.shipping_address.street}, `}
                      {selectedOrder.shipping_address.city}, {selectedOrder.shipping_address.state} {selectedOrder.shipping_address.postal_code}
                    </p>
                    <p className="text-sm text-muted-foreground mt-1">
                      {selectedOrder.shipping_label || selectedOrder.shipping_method || "Standard shipping"}
                    </p>
                  </div>
                </div>
              )}

              {/* Line Items */}
              {selectedOrder.line_items?.length > 0 && (
                <div>
                  <h4 className="font-medium mb-3 flex items-center gap-2">
                    <Package className="w-4 h-4" />
                    Items ({selectedOrder.item_count})
                  </h4>
                  <div className="border rounded-lg overflow-hidden">
                    <Table>
                      <TableHeader>
                        <TableRow>
                          <TableHead>Item</TableHead>
                          <TableHead className="text-right">Qty</TableHead>
                          <TableHead className="text-right">Price</TableHead>
                        </TableRow>
                      </TableHeader>
                      <TableBody>
                        {selectedOrder.line_items.map((item, idx) => (
                          <TableRow key={idx}>
                            <TableCell>
                              <p className="font-medium">{item.product_title || item.title}</p>
                              {item.variant_title && (
                                <p className="text-xs text-muted-foreground">{item.variant_title}</p>
                              )}
                            </TableCell>
                            <TableCell className="text-right">{item.quantity}</TableCell>
                            <TableCell className="text-right">${item.unit_price || item.price}</TableCell>
                          </TableRow>
                        ))}
                      </TableBody>
                    </Table>
                  </div>
                </div>
              )}

              <Separator />

              {/* Order Totals */}
              <div className="space-y-2">
                <div className="flex justify-between text-sm">
                  <span className="text-muted-foreground">Subtotal</span>
                  <span>${selectedOrder.order_subtotal}</span>
                </div>
                <div className="flex justify-between text-sm">
                  <span className="text-muted-foreground">Shipping</span>
                  <span>${selectedOrder.shipping_amount}</span>
                </div>
                {parseFloat(selectedOrder.refunded_amount || "0") > 0 && (
                  <div className="flex justify-between text-sm text-orange-600">
                    <span className="flex items-center gap-1">
                      <RotateCcw className="w-3 h-3" />
                      Refunded
                    </span>
                    <span>-${selectedOrder.refunded_amount}</span>
                  </div>
                )}
                <Separator />
                <div className="flex justify-between font-bold text-lg">
                  <span>Total</span>
                  <span>${selectedOrder.order_total}</span>
                </div>
              </div>

              {/* Error Info (if failed) */}
              {selectedOrder.status === "failed" && selectedOrder.error_message && (
                <div className="p-4 bg-red-50 border border-red-200 rounded-lg">
                  <p className="text-sm font-medium text-red-700 flex items-center gap-2">
                    <AlertCircle className="w-4 h-4" />
                    Error
                  </p>
                  <p className="text-sm text-red-600 mt-1">{selectedOrder.error_message}</p>
                </div>
              )}
            </div>
          )}
        </DialogContent>
      </Dialog>

      {/* Disconnect Confirmation */}
      <AlertDialog open={disconnectDialog} onOpenChange={setDisconnectDialog}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Disconnect Store?</AlertDialogTitle>
            <AlertDialogDescription>
              This will disconnect your Shopify store from Thumb. Your imported data will be preserved but no longer synced.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel data-testid="cancel-disconnect-btn">Cancel</AlertDialogCancel>
            <AlertDialogAction 
              onClick={handleDisconnect}
              className="bg-red-600 hover:bg-red-700"
              data-testid="confirm-disconnect-btn"
            >
              Disconnect
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  );
};

// ============== MAIN APP ==============
function App() {
  return (
    <div className="App">
      <Toaster position="top-right" richColors />
      <BrowserRouter>
        <Routes>
          <Route path="/" element={<ConnectPage />} />
          <Route path="/dashboard" element={<Dashboard />} />
        </Routes>
      </BrowserRouter>
    </div>
  );
}

export default App;
